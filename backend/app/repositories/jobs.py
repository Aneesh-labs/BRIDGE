"""State-machine-validated repository for durable analysis jobs and steps."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..core.exceptions import AppException
from ..db.models import AnalysisJob, AnalysisJobStep

VALID_JOB_TRANSITIONS: dict[str, set[str]] = {
    "QUEUED": {"DISPATCHING", "RUNNING", "PAUSED", "SUSPENDED", "WAITING", "CANCELLED", "FAILED", "DISPATCH_FAILED"},
    "DISPATCHING": {"QUEUED", "RUNNING", "RETRYING", "FAILED", "DISPATCH_FAILED", "CANCELLED"},
    "DISPATCH_FAILED": {"QUEUED", "DISPATCHING", "RUNNING", "RETRYING", "CANCELLED"},
    "RUNNING": {"QUEUED", "PARTIAL", "RETRYING", "PAUSED", "SUSPENDED", "WAITING", "COMPLETED", "FAILED", "DISPATCH_FAILED", "CANCELLED"},
    "PAUSED": {"RUNNING", "COMPLETED", "FAILED", "CANCELLED"},
    "SUSPENDED": {"RUNNING", "COMPLETED", "FAILED", "CANCELLED"},
    "WAITING": {"RUNNING", "COMPLETED", "FAILED", "CANCELLED"},
    "PARTIAL": {"QUEUED", "DISPATCHING", "RUNNING", "RETRYING", "COMPLETED", "FAILED"},
    "RETRYING": {"RUNNING", "PARTIAL", "COMPLETED", "FAILED", "CANCELLED"},
    "FAILED": {"QUEUED", "DISPATCHING", "RUNNING", "RETRYING"},
    "CANCELLED": {"QUEUED"},
    "COMPLETED": set(),
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AnalysisJobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id_and_owner(
        self, job_id: uuid.UUID, *, user_id: uuid.UUID
    ) -> AnalysisJob:
        stmt = (
            select(AnalysisJob)
            .options(selectinload(AnalysisJob.steps))
            .where(AnalysisJob.id == job_id, AnalysisJob.user_id == user_id)
        )
        job = (await self._session.execute(stmt)).scalar_one_or_none()
        if job is None:
            raise AppException("Analysis job not found.", error_code="JOB_NOT_FOUND", status_code=404)
        return job

    async def get_by_idempotency(
        self, *, user_id: uuid.UUID, idempotency_key: str
    ) -> AnalysisJob | None:
        stmt = (
            select(AnalysisJob)
            .options(selectinload(AnalysisJob.steps))
            .where(
                AnalysisJob.user_id == user_id,
                AnalysisJob.idempotency_key == idempotency_key,
            )
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list_by_owner(
        self, *, user_id: uuid.UUID, source_id: uuid.UUID | None = None, limit: int = 30
    ) -> list[AnalysisJob]:
        stmt = select(AnalysisJob).where(AnalysisJob.user_id == user_id)
        if source_id is not None:
            stmt = stmt.where(AnalysisJob.source_id == source_id)
        stmt = stmt.order_by(desc(AnalysisJob.created_at)).limit(max(1, min(limit, 100)))
        return list((await self._session.execute(stmt)).scalars().all())

    async def create_job(
        self,
        *,
        user_id: uuid.UUID,
        source_id: uuid.UUID,
        operation_type: str,
        idempotency_key: str,
        source_content_hash: str,
        workflow_version: str = "3.0.0",
        prompt_version: str = "2.0.0",
        schema_version: str = "1.0.0",
        total_units: int = 1,
        coverage_manifest: dict[str, Any] | None = None,
    ) -> AnalysisJob:
        job = AnalysisJob(
            user_id=user_id,
            source_id=source_id,
            operation_type=operation_type,
            idempotency_key=idempotency_key,
            source_content_hash=source_content_hash,
            workflow_version=workflow_version,
            prompt_version=prompt_version,
            schema_version=schema_version,
            status="QUEUED",
            current_stage="queued",
            progress_count=0,
            total_units=max(1, total_units),
            coverage_manifest=coverage_manifest or {},
        )
        self._session.add(job)
        await self._session.flush()
        return job

    def transition(
        self,
        job: AnalysisJob,
        new_status: str,
        *,
        stage: str | None = None,
        progress_count: int | None = None,
        total_units: int | None = None,
        error_category: str | None = None,
        safe_error_message: str | None = None,
    ) -> None:
        allowed = VALID_JOB_TRANSITIONS.get(job.status, set())
        if new_status != job.status and new_status not in allowed:
            raise AppException(
                f"Invalid job state transition: {job.status} -> {new_status}",
                error_code="INVALID_JOB_TRANSITION",
                status_code=409,
            )
        job.status = new_status
        if stage is not None:
            job.current_stage = stage
        if progress_count is not None:
            job.progress_count = progress_count
        if total_units is not None:
            job.total_units = max(1, total_units)
        if new_status == "RUNNING" and job.started_at is None:
            job.started_at = _utcnow()
        if new_status in {"COMPLETED", "FAILED", "CANCELLED"}:
            job.completed_at = _utcnow()
        job.error_category = error_category
        job.safe_error_message = safe_error_message

    async def upsert_step(
        self,
        *,
        job_id: uuid.UUID,
        step_key: str,
        stage_name: str,
        section_id: str | None = None,
        content_hash: str | None = None,
        status: str,
        output_payload: dict[str, Any] | None = None,
        error_message: str | None = None,
    ) -> AnalysisJobStep:
        stmt = select(AnalysisJobStep).where(
            AnalysisJobStep.job_id == job_id,
            AnalysisJobStep.step_key == step_key,
        )
        step = (await self._session.execute(stmt)).scalar_one_or_none()
        if step is None:
            step = AnalysisJobStep(
                job_id=job_id,
                step_key=step_key,
                stage_name=stage_name,
                section_id=section_id,
                content_hash=content_hash,
                status=status,
                output_payload=output_payload or {},
                error_message=error_message,
                attempts=1,
            )
            self._session.add(step)
            await self._session.flush()
            return step
        step.status = status
        step.attempts += 1
        if output_payload is not None:
            step.output_payload = output_payload
        step.error_message = error_message
        await self._session.flush()
        return step

    async def recover_stale_jobs(
        self,
        *,
        stale_before: datetime,
        run_status_lookup: Any | None = None,
    ) -> dict[str, int]:
        """Reconcile stale DISPATCHING/RUNNING jobs against Render GET /v1/flow-runs/{id}."""
        stmt = select(AnalysisJob).where(
            AnalysisJob.status.in_(("DISPATCHING", "RUNNING")),
            AnalysisJob.updated_at < stale_before,
        )
        stale = list((await self._session.execute(stmt)).scalars().all())
        counts = {
            "queued": 0,
            "active": 0,
            "waiting": 0,
            "completed": 0,
            "failed": 0,
            "cancelled": 0,
            "transient_error": 0,
            "dispatch_failed": 0,
        }
        for job in stale:
            remote_status = (
                await run_status_lookup(job.workflow_run_id)
                if (run_status_lookup is not None and job.workflow_run_id)
                else "unknown"
            )
            if remote_status == "pending":
                # Do NOT refresh execution heartbeat for pending; map to QUEUED
                self.transition(job, "QUEUED", stage="queued")
                counts["queued"] += 1
            elif remote_status == "running":
                counts["active"] += 1
            elif remote_status == "paused":
                self.transition(job, "PAUSED", stage=job.current_stage)
                counts["waiting"] += 1
            elif remote_status == "suspended":
                self.transition(job, "SUSPENDED", stage=job.current_stage)
                counts["waiting"] += 1
            elif remote_status == "sleeping":
                self.transition(job, "WAITING", stage=job.current_stage)
                counts["waiting"] += 1
            elif remote_status == "succeeded":
                self.transition(job, "COMPLETED", stage="completed")
                counts["completed"] += 1
            elif remote_status == "failed":
                self.transition(
                    job,
                    "FAILED",
                    stage=job.current_stage,
                    error_category="WORKFLOW_RUN_FAILED",
                    safe_error_message="Workflow run failed remotely. You can retry safely.",
                )
                counts["failed"] += 1
            elif remote_status == "canceled":
                self.transition(job, "CANCELLED", stage="cancelled")
                counts["cancelled"] += 1
            elif remote_status == "transient_error":
                # Temporary Render API 503/429 must NOT become a terminal failure
                counts["transient_error"] += 1
            else:
                # 404 not_found or missing workflow_run_id
                self.transition(
                    job,
                    "DISPATCH_FAILED",
                    stage=job.current_stage,
                    error_category="UNKNOWN_DISPATCH_OUTCOME",
                    safe_error_message="Workflow run status could not be confirmed; safe to retry.",
                )
                counts["dispatch_failed"] += 1
        if stale:
            await self._session.flush()
        return counts
