"""Common AI request, credential, and validation contracts."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, SecretStr

from .models import ProviderId

ResponseFormatType = Literal["text", "json", "json_schema"]


class ProviderCredentials(BaseModel):
    provider: ProviderId
    api_key: SecretStr
    connection_id: str | None = None


class CredentialValidationResult(BaseModel):
    valid: bool
    provider: ProviderId
    status: Literal["connected", "invalid_credentials", "needs_attention", "rate_limited", "error"]
    message: str
    checked_endpoint: str | None = None


class AIMessage(BaseModel):
    role: Literal["system", "user", "assistant"] = "user"
    content: str
    image_urls: list[str] = Field(default_factory=list)


class NormalizedAIRequest(BaseModel):
    task_id: str
    user_id: str | None = None
    request_id: str = ""
    system_instruction: str | None = None
    messages: list[AIMessage] = Field(default_factory=list)
    response_format: ResponseFormatType = "text"
    json_schema: dict[str, Any] | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_output_tokens: int | None = Field(default=None, ge=1)
    stream: bool = False
    preferred_provider: ProviderId | None = None
    preferred_model_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
