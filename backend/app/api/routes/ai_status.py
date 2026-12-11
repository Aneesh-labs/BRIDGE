"""Safe AI provider configuration status endpoint (never exposes secrets)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ...core.config import Settings
from ..deps import get_app_settings

router = APIRouter(prefix="/ai", tags=["ai"])


class AIStatusResponse(BaseModel):
    provider: str
    configured: bool
    default_model: str | None
    timeout_seconds: float
    max_retries: int


@router.get("/status", response_model=AIStatusResponse)
async def get_ai_status(
    settings: Settings = Depends(get_app_settings),
) -> AIStatusResponse:
    has_key = bool(
        settings.gemini_api_key is not None and settings.gemini_api_key.get_secret_value().strip()
    )
    return AIStatusResponse(
        provider="gemini",
        configured=has_key,
        default_model=settings.gemini_default_model,
        timeout_seconds=settings.gemini_timeout_seconds,
        max_retries=settings.gemini_max_retries,
    )
