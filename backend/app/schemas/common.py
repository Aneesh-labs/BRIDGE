"""Common Pydantic response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    success: bool = False
    error_code: str
    message: str
    details: dict[str, Any] | list[Any] | None = None
    request_id: str | None = None


class HealthResponse(BaseModel):
    status: str
    app_name: str
    environment: str
    api_version: str
    timestamp: datetime


class ReadinessResponse(BaseModel):
    status: str
    database: str
    file_storage: str = "unknown"
    analysis_jobs: str = "unknown"
    ai_gateway: str = "unknown"
    detail: str
    timestamp: datetime
