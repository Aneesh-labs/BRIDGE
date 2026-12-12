"""Normalized AI response and streaming event contracts."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from .models import ProviderId


class TokenUsage(BaseModel):
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    provider_reported_cost_usd: float | None = None


class FallbackInfo(BaseModel):
    fallback_used: bool = False
    original_provider: ProviderId | None = None
    original_model_id: str | None = None
    reason: str | None = None


class NormalizedAIResponse(BaseModel):
    request_id: str
    task_id: str
    provider: ProviderId
    model_id: str
    content: str = ""
    structured_output: dict[str, Any] | list[Any] | None = None
    finish_reason: str | None = None
    usage: TokenUsage = Field(default_factory=TokenUsage)
    provider_request_id: str | None = None
    duration_ms: float = 0.0
    fallback: FallbackInfo = Field(default_factory=FallbackInfo)
    validation_status: Literal["valid", "unvalidated", "invalid"] = "valid"
    raw_metadata: dict[str, Any] = Field(default_factory=dict)


class StreamEvent(BaseModel):
    type: Literal["started", "delta", "usage", "completed", "failed"]
    request_id: str
    content: str | None = None
    provider: ProviderId | None = None
    model_id: str | None = None
    usage: TokenUsage | None = None
    error: str | None = None
