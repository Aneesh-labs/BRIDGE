"""Hardening & mocked E2E tests for BRIDGE 3.0 production readiness."""

from __future__ import annotations

import asyncio
import uuid
from types import SimpleNamespace
from typing import Any

import httpx
from pydantic import SecretStr

from app.core.config import Settings
from app.ingestion.doc_intelligence import SectionNode
from app.repositories.jobs import VALID_JOB_TRANSITIONS
from app.services.map_reduce_analysis import split_section_for_budget
from app.workflows.dispatcher import WorkflowDispatcher


def test_production_refuses_inline_async_workflow_backend() -> None:
    async def _run() -> None:
        settings = Settings(
            environment="production",
            database_url="postgresql+asyncpg://u:p@localhost/db",
            jwt_secret_key=SecretStr("prod-secret-long-enough"),
            workflow_backend="inline_async",
        )
        dispatcher = WorkflowDispatcher(
            settings=settings,
            session_factory=SimpleNamespace(),  # type: ignore[arg-type]
        )
        res = await dispatcher.dispatch_analysis_job(
            job_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            idempotency_key="idem-prod-1",
        )
        assert res.dispatched is False
        assert "render_workflows" in res.message

    asyncio.run(_run())


def test_render_workflows_sends_idempotency_key_header() -> None:
    async def _run() -> None:
        seen_headers: dict[str, str] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen_headers.update(dict(request.headers))
            return httpx.Response(201, json={"id": "rw-999"})

        settings = Settings(
            environment="production",
            database_url="postgresql+asyncpg://u:p@localhost/db",
            jwt_secret_key=SecretStr("prod-secret-long-enough"),
            workflow_backend="render_workflows",
            render_api_key=SecretStr("rnd_key"),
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
            idempotency_key="idem-key-xyz",
        )
        assert res.dispatched is True
        assert seen_headers.get("idempotency-key") == "idem-key-xyz"

    asyncio.run(_run())


def test_dispatch_failed_is_recoverable_state() -> None:
    assert "DISPATCH_FAILED" in VALID_JOB_TRANSITIONS["DISPATCHING"]
    assert "QUEUED" in VALID_JOB_TRANSITIONS["DISPATCH_FAILED"]


def test_single_oversized_paragraph_splits_without_truncation() -> None:
    huge_para = " ".join(f"Sentence{i}." for i in range(400))
    sec = SectionNode(
        section_id="sec_huge",
        title="Huge Section",
        level=1,
        page_start=1,
        page_end=3,
        section_path=("Huge Section",),
        body_text=huge_para,
        equations=(),
        definitions=(),
        segment_ids=("seg1",),
    )
    chunks = split_section_for_budget(sec, max_chars=600)
    assert len(chunks) >= 3
    assert chunks[0]["chunk_index"] == 1
    assert chunks[0]["total_chunks"] == len(chunks)
    reconstructed = " ".join(c["body_text"] for c in chunks)
    assert "Sentence0." in reconstructed
    assert "Sentence399." in reconstructed
