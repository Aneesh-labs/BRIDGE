"""Workflow dispatcher supporting Render Workflows API and inline async background tasks."""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..bridge_language.providers import AIProvider
from ..core.config import Settings
from ..services.map_reduce_analysis import MapReduceJobRunner
from .contracts import WorkflowDispatchResult

logger = logging.getLogger("bridge.workflows")

_ACTIVE_BACKGROUND_TASKS: set[asyncio.Task[Any]] = set()


class WorkflowDispatcher:
    """Dispatches durable analysis jobs without blocking HTTP request lifecycle."""

    def __init__(
        self,
        *,
        settings: Settings,
        session_factory: async_sessionmaker[AsyncSession],
        provider_override: AIProvider | None = None,
        http_transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._provider_override = provider_override
        self._http_transport = http_transport

    async def dispatch_analysis_job(
        self,
        *,
        job_id: uuid.UUID,
        source_id: uuid.UUID | None = None,
        user_id: uuid.UUID,
        source_content_hash: str | None = None,
        idempotency_key: str | None = None,
    ) -> WorkflowDispatchResult:
        if self._settings.environment == "production" and self._settings.workflow_backend != "render_workflows":
            return WorkflowDispatchResult(
                backend="render_workflows",
                dispatched=False,
                message="Production requires WORKFLOW_BACKEND=render_workflows; non-durable inline_async is disabled in production.",
            )

        if self._settings.workflow_backend == "render_workflows":
            if not self._settings.render_api_key or not self._settings.render_workflow_slug:
                return WorkflowDispatchResult(
                    backend="render_workflows",
                    dispatched=False,
                    message="RENDER_API_KEY and RENDER_WORKFLOW_SLUG are required for render_workflows.",
                )
            slug = self._settings.render_workflow_slug
            flow_id = slug if "/" in slug else f"{slug}/bridge_analysis_flow"
            url = "https://api.render.com/v1/flow-runs"
            headers = {
                "Authorization": f"Bearer {self._settings.render_api_key.get_secret_value()}",
                "Content-Type": "application/json",
            }
            payload: dict[str, Any] = {
                "flow": flow_id,
                "input": {
                    "analysis_job_id": str(job_id),
                    "source_id": str(source_id) if source_id else "",
                    "user_id": str(user_id),
                    **({"content_hash": source_content_hash} if source_content_hash else {}),
                },
            }
            if idempotency_key:
                payload["idempotencyKey"] = idempotency_key
            async with httpx.AsyncClient(timeout=15.0, transport=self._http_transport) as client:
                resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code >= 400:
                return WorkflowDispatchResult(
                    backend="render_workflows",
                    dispatched=False,
                    message=f"Render Workflows dispatch failed (HTTP {resp.status_code}).",
                )
            body = resp.json() if resp.content else {}
            return WorkflowDispatchResult(
                backend="render_workflows",
                dispatched=True,
                workflow_run_id=str(body.get("id") or body.get("run_id") or ""),
                message="Dispatched to Render Workflows.",
            )

        # Inline durable async background execution (survives HTTP client disconnect)
        runner = MapReduceJobRunner(
            session_factory=self._session_factory,
            settings=self._settings,
            provider_override=self._provider_override,
        )

        async def _bg() -> None:
            try:
                await runner.run_job(job_id=job_id, user_id=user_id)
            except Exception as exc:
                logger.exception("Background analysis job %s failed: %s", job_id, type(exc).__name__)

        task = asyncio.create_task(_bg())
        _ACTIVE_BACKGROUND_TASKS.add(task)
        task.add_done_callback(_ACTIVE_BACKGROUND_TASKS.discard)
        return WorkflowDispatchResult(
            backend="inline_async",
            dispatched=True,
            workflow_run_id=f"dev-non-durable-{job_id.hex[:12]}",
            message="Dispatched to non-durable development/test inline_async runner.",
        )

    async def get_run_status(self, workflow_run_id: str) -> str:
        """Query Render GET /v1/flow-runs/{flowRunId}; distinguishes transient errors from 404."""
        if (
            self._settings.workflow_backend != "render_workflows"
            or not self._settings.render_api_key
            or not workflow_run_id
        ):
            return "unknown"
        url = f"https://api.render.com/v1/flow-runs/{workflow_run_id}"
        headers = {"Authorization": f"Bearer {self._settings.render_api_key.get_secret_value()}"}
        try:
            async with httpx.AsyncClient(timeout=10.0, transport=self._http_transport) as client:
                resp = await client.get(url, headers=headers)
            if resp.status_code == 404:
                return "not_found"
            if resp.status_code in (429, 500, 502, 503, 504):
                return "transient_error"
            if resp.status_code != 200:
                return "unknown"
            body = resp.json() if resp.content else {}
            return str(body.get("status") or "unknown").lower()
        except Exception:
            return "transient_error"
