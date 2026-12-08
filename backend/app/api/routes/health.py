"""Application liveness health check route."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ...core.config import Settings, get_settings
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
    """Check whether the configured database is reachable."""
    db_manager: DatabaseManager | None = getattr(request.app.state, "db_manager", None)
    if db_manager is None:
        payload = ReadinessResponse(
            status="not_ready",
            database="unconfigured",
            detail="Database manager is not initialized.",
            timestamp=datetime.now(timezone.utc),
        )
        return JSONResponse(status_code=503, content=payload.model_dump(mode="json"))

    ok, detail = await db_manager.check_connection()
    payload = ReadinessResponse(
        status="ready" if ok else "not_ready",
        database="connected" if ok else ("unconfigured" if not db_manager.is_configured else "unreachable"),
        detail=detail,
        timestamp=datetime.now(timezone.utc),
    )
    return JSONResponse(status_code=200 if ok else 503, content=payload.model_dump(mode="json"))
