"""Application service for durable AnalysisJob lifecycle (create, poll, retry, cancel)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..bridge_language.providers import AIProvider
from ..core.config import Settings
from ..core.exceptions import AppException
from ..db.models import AnalysisJob
from ..ingestion.doc_intelligence import build_hierarchical_document
from ..repositories.domain import SourceRecordRepository
from ..repositories.jobs import AnalysisJobRepository
from ..services.map_reduce_analysis import (
    PIPELINE_VERSION,
    PROMPT_VERSION,
    SCHEMA_VERSION,
    build_coverage_manifest,
    group_chunks_into_batches,
)
from ..services.ulr_query import load_user_ulr_documents
from .dispatcher import WorkflowDispatcher


class AnalysisJobService:
    def __init__(
        self,
        *,
        session: AsyncSession,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        provider_override: AIProvider | None = None,
    ) -> None:
        self._session = session
        self._session_factory = session_factory
        self._settings = settings
        self._provider_override = provider_override
        self._jobs = AnalysisJobRepository(session)
        self._sources = SourceRecordRepository(session)

    async def start_or_get_job(
        self,
        *,
        user_id: uuid.UUID,
        source_id: uuid.UUID,
        operation_type: str = "analyze_notes",
        force_regenerate: bool = False,
        dispatch_immediately: bool = True,
    ) -> AnalysisJob:
        await self._sources.get_by_id_and_owner(source_id, user_id=user_id)
        ulr_map = await load_user_ulr_documents(self._session, user_id=user_id, limit=100)
        pair = ulr_map.get(str(source_id))
        if pair is None:
            raise AppException(
                "ULR representation has not been generated for this material yet.",
                error_code="ULR_NOT_FOUND",
                status_code=404,
            )
        ulr_doc = pair[1]
        hdoc = build_hierarchical_document(ulr_doc)
        idem_suffix = f":{uuid.uuid4().hex[:8]}" if force_regenerate else ""
        idem_key = f"{user_id}:{source_id}:{operation_type}:{hdoc.content_hash}:{PROMPT_VERSION}:{PIPELINE_VERSION}{idem_suffix}"

        if not force_regenerate:
            existing = await self._jobs.get_by_idempotency(user_id=user_id, idempotency_key=idem_key)
            if existing is not None:
                if existing.status in {
                    "QUEUED",
                    "DISPATCHING",
                    "RUNNING",
                    "PAUSED",
                    "SUSPENDED",
                    "WAITING",
                    "PARTIAL",
                    "COMPLETED",
                }:
                    return existing
                if existing.status in {"FAILED", "DISPATCH_FAILED", "CANCELLED"}:
                    return await self.retry_job(
                        job_id=existing.id,
                        user_id=user_id,
                        dispatch_immediately=dispatch_immediately,
                    )

        batches = group_chunks_into_batches(hdoc.sections)
        manifest = build_coverage_manifest(hdoc)
        try:
            job = await self._jobs.create_job(
                user_id=user_id,
                source_id=source_id,
                operation_type=operation_type,
                idempotency_key=idem_key,
                source_content_hash=hdoc.content_hash,
                workflow_version=PIPELINE_VERSION,
                prompt_version=PROMPT_VERSION,
                schema_version=SCHEMA_VERSION,
                total_units=max(1, len(batches) + 3),
                coverage_manifest=manifest,
            )
        except IntegrityError:
            await self._session.rollback()
            existing = await self._jobs.get_by_idempotency(user_id=user_id, idempotency_key=idem_key)
            if existing is not None:
                return existing
            raise
        self._jobs.transition(job, "DISPATCHING", stage="dispatching")
        await self._session.commit()

        if dispatch_immediately:
            dispatcher = WorkflowDispatcher(
                settings=self._settings,
                session_factory=self._session_factory,
                provider_override=self._provider_override,
            )
            res = await dispatcher.dispatch_analysis_job(
                job_id=job.id,
                source_id=source_id,
                user_id=user_id,
                source_content_hash=job.source_content_hash,
                idempotency_key=job.idempotency_key,
            )
            if res.dispatched:
                job.workflow_run_id = res.workflow_run_id
                self._jobs.transition(job, "RUNNING", stage="map_knowledge")
            else:
                self._jobs.transition(
                    job,
                    "DISPATCH_FAILED",
                    stage="dispatching",
                    error_category="WORKFLOW_DISPATCH_FAILED",
                    safe_error_message=res.message,
                )
            await self._session.commit()

        return await self._jobs.get_by_id_and_owner(job.id, user_id=user_id)

    async def get_job(self, *, job_id: uuid.UUID, user_id: uuid.UUID) -> AnalysisJob:
        return await self._jobs.get_by_id_and_owner(job_id, user_id=user_id)

    async def list_jobs(
        self, *, user_id: uuid.UUID, source_id: uuid.UUID | None = None
    ) -> list[AnalysisJob]:
        return await self._jobs.list_by_owner(user_id=user_id, source_id=source_id)

    async def retry_job(
        self, *, job_id: uuid.UUID, user_id: uuid.UUID, dispatch_immediately: bool = True
    ) -> AnalysisJob:
        job = await self._jobs.get_by_id_and_owner(job_id, user_id=user_id)
        if job.status not in {"FAILED", "DISPATCH_FAILED", "PARTIAL", "CANCELLED"}:
            raise AppException(
                f"Job in status '{job.status}' cannot be retried.",
                error_code="JOB_NOT_RETRYABLE",
                status_code=409,
            )
        job.retry_count += 1
        job.cancellation_requested = False
        self._jobs.transition(job, "QUEUED", stage="queued", error_category=None, safe_error_message=None)
        await self._session.commit()

        if dispatch_immediately:
            dispatcher = WorkflowDispatcher(
                settings=self._settings,
                session_factory=self._session_factory,
                provider_override=self._provider_override,
            )
            self._jobs.transition(job, "DISPATCHING", stage="dispatching")
            await self._session.commit()
            res = await dispatcher.dispatch_analysis_job(
                job_id=job.id,
                source_id=job.source_id,
                user_id=user_id,
                source_content_hash=job.source_content_hash,
                idempotency_key=f"{job.idempotency_key}:r{job.retry_count}",
            )
            if res.dispatched:
                job.workflow_run_id = res.workflow_run_id
                self._jobs.transition(job, "RUNNING", stage="resuming")
            else:
                self._jobs.transition(
                    job,
                    "DISPATCH_FAILED",
                    stage="dispatching",
                    error_category="WORKFLOW_DISPATCH_FAILED",
                    safe_error_message=res.message,
                )
            await self._session.commit()
        return await self._jobs.get_by_id_and_owner(job.id, user_id=user_id)

    async def cancel_job(self, *, job_id: uuid.UUID, user_id: uuid.UUID) -> AnalysisJob:
        job = await self._jobs.get_by_id_and_owner(job_id, user_id=user_id)
        if job.status in {"COMPLETED", "FAILED", "CANCELLED"}:
            return job
        job.cancellation_requested = True
        if job.status in {"QUEUED", "DISPATCHING"}:
            self._jobs.transition(job, "CANCELLED", stage="cancelled")
        await self._session.commit()
        return job
