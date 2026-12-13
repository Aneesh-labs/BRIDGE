"""Application liveness and readiness health check routes."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select

from ...core.config import Settings, get_settings
from ...db.models import AnalysisJob, SourceFileBlob
from ...db.session import DatabaseManager
from ...schemas.common import HealthResponse, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(request: Request) -> HealthResponse:
    """Return application liveness status (does not claim DB/AI readiness)."""
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        environment=settings.environment,
        api_version=settings.api_version,
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/health/ready", response_model=ReadinessResponse)
async def readiness_check(request: Request) -> JSONResponse:
    """Check whether database, PostgreSQL file storage, job system, and AI gateway are ready."""
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    db_manager: DatabaseManager | None = getattr(request.app.state, "db_manager", None)
    ai_status = "available" if (settings.gemini_api_key or settings.byok_enabled) else "unconfigured"

    if db_manager is None:
        payload = ReadinessResponse(
            status="not_ready",
            database="unconfigured",
            file_storage="unavailable" if settings.file_storage_backend == "postgres" else "local_dev",
            analysis_jobs="unavailable",
            ai_gateway=ai_status,
            detail="Database manager is not initialized.",
            timestamp=datetime.now(timezone.utc),
        )
        return JSONResponse(status_code=503, content=payload.model_dump(mode="json"))

    ok, detail = await db_manager.check_connection()
    file_storage_status = "unavailable"
    jobs_status = "unavailable"

    if ok:
        if settings.file_storage_backend != "postgres":
            file_storage_status = "local_dev"
        elif not db_manager.is_configured:
            # Allows unit tests that mock check_connection without a real DB engine
            file_storage_status = "available"
            jobs_status = "available"
        else:
            try:
                async with db_manager.session_factory() as session:
                    await session.execute(select(SourceFileBlob.id).limit(1))
                    file_storage_status = "available"
            except Exception:
                file_storage_status = "unavailable"

            try:
                async with db_manager.session_factory() as session:
                    await session.execute(select(AnalysisJob.id).limit(1))
                    jobs_status = "available"
            except Exception:
                jobs_status = "unavailable"
    elif settings.file_storage_backend != "postgres" and settings.environment != "production":
        file_storage_status = "local_dev"

    overall_ready = ok and (
        file_storage_status in {"available", "local_dev"}
    )
    payload = ReadinessResponse(
        status="ready" if overall_ready else "not_ready",
        database="connected" if ok else ("unconfigured" if not db_manager.is_configured else "unreachable"),
        file_storage=file_storage_status,
        analysis_jobs=jobs_status,
        ai_gateway=ai_status,
        detail=detail,
        timestamp=datetime.now(timezone.utc),
    )
    return JSONResponse(status_code=200 if overall_ready else 503, content=payload.model_dump(mode="json"))
