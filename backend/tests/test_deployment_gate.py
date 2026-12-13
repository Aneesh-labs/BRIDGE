"""Final deployment gate tests for Render idempotencyKey, flow slug, stale reconciliation, and token budgets."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

import httpx
from pydantic import SecretStr

from app.core.config import Settings
from app.ingestion.doc_intelligence import SectionNode
from app.repositories.jobs import AnalysisJobRepository
from app.services.map_reduce_analysis import group_chunks_into_batches
from app.workflows.dispatcher import WorkflowDispatcher


def test_render_dispatch_uses_body_idempotency_key_and_flow_slug() -> None:
    async def _run() -> None:
        captured: dict[str, Any] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["url"] = str(request.url)
            captured["body"] = json.loads(request.content)
            return httpx.Response(201, json={"id": "rw-run-777"})

        settings = Settings(
            environment="production",
            database_url="postgresql+asyncpg://u:p@localhost/db",
            jwt_secret_key=SecretStr("prod-secret-long-enough"),
            workflow_backend="render_workflows",
            render_api_key=SecretStr("rnd_live_key"),
            render_workflow_slug="bridge-workflows",
        )
        dispatcher = WorkflowDispatcher(
            settings=settings,
            session_factory=SimpleNamespace(),  # type: ignore[arg-type]
            http_transport=httpx.MockTransport(handler),
        )
        res = await dispatcher.dispatch_analysis_job(
            job_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            idempotency_key="idem-24h-key",
        )
        assert res.dispatched is True
        assert captured["url"].endswith("/workflows/bridge-workflows/bridge_analysis_flow/runs")
        assert captured["body"]["idempotencyKey"] == "idem-24h-key"

    asyncio.run(_run())


def test_reconcile_stale_jobs_respects_remote_render_run_status() -> None:
    async def _run() -> None:
        now = datetime.now(timezone.utc)
        old = now - timedelta(minutes=30)

        def _mk_job(run_id: str | None) -> Any:
            return SimpleNamespace(
                id=uuid.uuid4(),
                status="RUNNING",
                current_stage="map_knowledge",
                progress_count=1,
                total_units=4,
                workflow_run_id=run_id,
                updated_at=old,
                started_at=old,
                completed_at=None,
                error_category=None,
                safe_error_message=None,
            )

        jobs = [
            _mk_job("run-active"),
            _mk_job("run-done"),
            _mk_job("run-fail"),
            _mk_job("run-cancel"),
            _mk_job(None),
        ]

        class _FakeSession:
            async def execute(self, _stmt: Any) -> Any:
                return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: jobs))

            async def flush(self) -> None:
                pass

        async def _lookup(run_id: str) -> str:
            return {
                "run-active": "running",
                "run-done": "completed",
                "run-fail": "failed",
                "run-cancel": "canceled",
            }.get(run_id, "unknown")

        repo = AnalysisJobRepository(_FakeSession())  # type: ignore[arg-type]
        counts = await repo.recover_stale_jobs(stale_before=now, run_status_lookup=_lookup)
        assert counts == {"active": 1, "completed": 1, "failed": 1, "cancelled": 1, "dispatch_failed": 1}
        assert jobs[0].status == "RUNNING"
        assert jobs[1].status == "COMPLETED"
        assert jobs[2].status == "FAILED"
        assert jobs[3].status == "CANCELLED"
        assert jobs[4].status == "DISPATCH_FAILED"

    asyncio.run(_run())


def test_token_budget_splits_batches_across_equations_and_tables() -> None:
    secs = tuple(
        SectionNode(
            section_id=f"s{i}",
            title=f"Sec {i}",
            level=1,
            page_start=i + 1,
            page_end=i + 1,
            section_path=(f"Sec {i}",),
            body_text="E = mc^2. " * 120,  # ~1200 chars -> ~300 tokens each
            equations=("E = mc^2",),
            definitions=(),
            segment_ids=(f"seg{i}",),
        )
        for i in range(6)
    )
    batches = group_chunks_into_batches(secs, max_batch_chars=50000, max_batch_tokens=700)
    assert len(batches) >= 3
