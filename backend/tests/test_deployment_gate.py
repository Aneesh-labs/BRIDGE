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
            return httpx.Response(202, json={"id": "rw-run-777"})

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
        sid = uuid.uuid4()
        res = await dispatcher.dispatch_analysis_job(
            job_id=uuid.uuid4(),
            source_id=sid,
            user_id=uuid.uuid4(),
            idempotency_key="idem-24h-key",
        )
        assert res.dispatched is True
        assert captured["url"] == "https://api.render.com/v1/flow-runs"
        assert captured["body"]["flow"] == "bridge-workflows/bridge_analysis_flow"
        assert captured["body"]["input"]["source_id"] == str(sid)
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
            _mk_job("run-pending"),
            _mk_job("run-running"),
            _mk_job("run-succeeded"),
            _mk_job("run-failed"),
            _mk_job("run-canceled"),
            _mk_job("run-paused"),
            _mk_job("run-suspended"),
            _mk_job("run-sleeping"),
            _mk_job("run-503"),
            _mk_job(None),
        ]

        class _FakeSession:
            async def execute(self, _stmt: Any) -> Any:
                return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: jobs))

            async def flush(self) -> None:
                pass

        async def _lookup(run_id: str) -> str:
            return {
                "run-pending": "pending",
                "run-running": "running",
                "run-succeeded": "succeeded",
                "run-failed": "failed",
                "run-canceled": "canceled",
                "run-paused": "paused",
                "run-suspended": "suspended",
                "run-sleeping": "sleeping",
                "run-503": "transient_error",
            }.get(run_id, "not_found")

        repo = AnalysisJobRepository(_FakeSession())  # type: ignore[arg-type]
        counts = await repo.recover_stale_jobs(stale_before=now, run_status_lookup=_lookup)
        assert counts == {
            "queued": 1,
            "active": 1,
            "waiting": 3,
            "completed": 1,
            "failed": 1,
            "cancelled": 1,
            "transient_error": 1,
            "dispatch_failed": 1,
        }
        assert jobs[0].status == "QUEUED"
        assert jobs[0].updated_at == old  # heartbeat NOT refreshed for pending
        assert jobs[1].status == "RUNNING"
        assert jobs[2].status == "COMPLETED"
        assert jobs[3].status == "FAILED"
        assert jobs[4].status == "CANCELLED"
        assert jobs[5].status == "PAUSED"
        assert jobs[6].status == "SUSPENDED"
        assert jobs[7].status == "WAITING"
        assert jobs[8].status == "RUNNING"  # 503 transient error does NOT fail job
        assert jobs[9].status == "DISPATCH_FAILED"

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


def test_start_or_get_job_retries_existing_failed_job_instead_of_duplicate_insert(monkeypatch: Any) -> None:
    from app.ulr.schema import ULRConcept, ULRDocument, ULRSourceReference
    from app.workflows.job_service import AnalysisJobService

    uid = uuid.uuid4()
    sid = uuid.uuid4()
    sref = ULRSourceReference(source_id=str(sid), filename="Ch1.pdf", page_number=1, segment_id="seg1")
    ulr = ULRDocument(
        source_id=str(sid),
        concepts=[ULRConcept(id="c1", title="T", summary="Body", source_ref=sref, extraction_method="t")],
    )
    existing_job = SimpleNamespace(
        id=uuid.uuid4(),
        user_id=uid,
        source_id=sid,
        operation_type="analyze_notes",
        status="DISPATCH_FAILED",
        idempotency_key="idem-1",
        retry_count=0,
        cancellation_requested=False,
    )
    retried_called = {"ok": False}

    class _FakeJobsRepo:
        def __init__(self, _s: Any) -> None:
            pass

        async def get_by_idempotency(self, *, user_id: uuid.UUID, idempotency_key: str) -> Any:
            return existing_job

    class _FakeSourcesRepo:
        def __init__(self, _s: Any) -> None:
            pass

        async def get_by_id_and_owner(self, source_id: uuid.UUID, *, user_id: uuid.UUID) -> Any:
            return SimpleNamespace(id=source_id)

    monkeypatch.setattr("app.workflows.job_service.AnalysisJobRepository", _FakeJobsRepo)
    monkeypatch.setattr("app.workflows.job_service.SourceRecordRepository", _FakeSourcesRepo)

    async def _fake_load(_s: Any, *, user_id: uuid.UUID, limit: int = 100) -> dict[str, Any]:
        return {str(sid): (SimpleNamespace(id=uuid.uuid4()), ulr)}

    monkeypatch.setattr("app.workflows.job_service.load_user_ulr_documents", _fake_load)

    svc = AnalysisJobService(
        session=SimpleNamespace(),  # type: ignore[arg-type]
        session_factory=SimpleNamespace(),  # type: ignore[arg-type]
        settings=Settings(environment="testing"),
    )

    async def _fake_retry(*, job_id: uuid.UUID, user_id: uuid.UUID, dispatch_immediately: bool = True) -> Any:
        retried_called["ok"] = True
        return existing_job

    monkeypatch.setattr(svc, "retry_job", _fake_retry)
    res = asyncio.run(svc.start_or_get_job(user_id=uid, source_id=sid, dispatch_immediately=False))
    assert res is existing_job
    assert retried_called["ok"] is True
