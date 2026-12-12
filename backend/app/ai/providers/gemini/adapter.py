"""Google Gemini Developer API adapter implementing AIProviderAdapter."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, AsyncIterator

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from ...domain import (
    AIErrorCategory,
    AIHubError,
    AvailabilityStatus,
    CapabilitySupport,
    CredentialValidationResult,
    FreeStatus,
    LifecycleStatus,
    ModelCapabilities,
    ModelCataloguePage,
    NormalizedAIRequest,
    NormalizedAIResponse,
    NormalizedModel,
    PricingInfo,
    ProviderCredentials,
    ProviderId,
    StreamEvent,
    TokenUsage,
)


def _strip_json_fences(raw: str) -> str:
    text = (raw or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def _map_gemini_error(exc: Exception, *, model_id: str | None = None) -> AIHubError:
    msg = str(exc)
    low = msg.lower()
    if isinstance(exc, genai_errors.APIError):
        code = getattr(exc, "code", None)
        if code in (401, 403) or "api_key_invalid" in low or "permission" in low:
            return AIHubError(
                "Google AI API key is invalid or lacks permission.",
                category=AIErrorCategory.INVALID_API_KEY,
                provider="gemini",
                model_id=model_id,
                status_code=code,
            )
        if code == 429 or "resource_exhausted" in low or "quota" in low:
            return AIHubError(
                "Google AI rate limit or quota exceeded.",
                category=AIErrorCategory.RATE_LIMIT,
                provider="gemini",
                model_id=model_id,
                status_code=429,
            )
        if code == 404 or "not_found" in low:
            return AIHubError(
                f"Gemini model '{model_id}' was not found.",
                category=AIErrorCategory.MODEL_NOT_FOUND,
                provider="gemini",
                model_id=model_id,
                status_code=404,
            )
        if code == 400:
            return AIHubError(
                f"Invalid request for Gemini: {msg[:200]}",
                category=AIErrorCategory.INVALID_REQUEST,
                provider="gemini",
                model_id=model_id,
                status_code=400,
            )
        if code and code >= 500:
            return AIHubError(
                "Google AI service temporarily unavailable.",
                category=AIErrorCategory.SERVER_ERROR,
                provider="gemini",
                model_id=model_id,
                status_code=code,
            )
    if "timeout" in low or isinstance(exc, asyncio.TimeoutError):
        return AIHubError(
            "Google AI request timed out.",
            category=AIErrorCategory.TIMEOUT,
            provider="gemini",
            model_id=model_id,
        )
    return AIHubError(
        "Google AI request failed.",
        category=AIErrorCategory.UNKNOWN,
        provider="gemini",
        model_id=model_id,
    )


def _normalize_gemini_model(raw: Any) -> NormalizedModel | None:
    name = getattr(raw, "name", None) or ""
    if not name:
        return None
    model_id = name[7:] if name.startswith("models/") else name
    actions = [str(a).lower() for a in (getattr(raw, "supported_actions", None) or [])]
    if actions and not any("generatecontent" in a or "interaction" in a for a in actions):
        # Skip embedding/aqa-only models from generation catalogue unless listed
        if "embedcontent" in actions and "generatecontent" not in actions:
            return None

    low_id = model_id.lower()
    is_legacy = any(x in low_id for x in ("gemini-1.", "gemini-2.0", "gemini-2.5", "gemini-4-argon"))
    lifecycle = LifecycleStatus.DEPRECATED if is_legacy else LifecycleStatus.ACTIVE
    availability = AvailabilityStatus.DEPRECATED if is_legacy else AvailabilityStatus.LISTED

    return NormalizedModel(
        provider="gemini",
        model_id=model_id,
        display_name=getattr(raw, "display_name", None) or model_id,
        description=getattr(raw, "description", None),
        model_organization="google",
        context_window=getattr(raw, "input_token_limit", None),
        maximum_output_tokens=getattr(raw, "output_token_limit", None),
        input_modalities=["text", "image", "audio", "video"],
        output_modalities=["text"],
        capabilities=ModelCapabilities(
            vision=CapabilitySupport.SUPPORTED if "gemini" in low_id else CapabilitySupport.UNKNOWN,
            structured_output=CapabilitySupport.SUPPORTED,
            json_schema=CapabilitySupport.SUPPORTED,
            tool_calling=CapabilitySupport.SUPPORTED if "gemini" in low_id else CapabilitySupport.UNKNOWN,
            streaming=CapabilitySupport.SUPPORTED,
            reasoning_controls=CapabilitySupport.SUPPORTED if "gemini-4" in low_id else CapabilitySupport.UNKNOWN,
            source="gemini_models_api",
            confidence="medium",
        ),
        pricing=PricingInfo(source="gemini_catalogue", currency="USD"),
        free_status=FreeStatus.UNKNOWN,
        availability=availability,
        lifecycle=lifecycle,
    )


class GeminiAdapter:
    """Adapter for Google Gemini Developer API using google-genai SDK."""

    provider_id: ProviderId = "gemini"

    def __init__(self, *, timeout_seconds: float = 45.0) -> None:
        self._timeout_seconds = timeout_seconds

    def _build_client(self, api_key: str) -> genai.Client:
        return genai.Client(api_key=api_key)

    async def validate_credentials(
        self,
        credentials: ProviderCredentials,
    ) -> CredentialValidationResult:
        try:
            client = self._build_client(credentials.api_key.get_secret_value())
            models = await asyncio.to_thread(lambda: list(client.models.list()))
            return CredentialValidationResult(
                valid=True,
                provider="gemini",
                status="connected",
                message=f"Verified Google AI access ({len(models)} models listed).",
                checked_endpoint="models.list",
            )
        except Exception as exc:
            err = _map_gemini_error(exc)
            status = "rate_limited" if err.category == AIErrorCategory.RATE_LIMIT else "invalid_credentials"
            return CredentialValidationResult(
                valid=False,
                provider="gemini",
                status=status,
                message=err.message,
                checked_endpoint="models.list",
            )

    async def list_models(
        self,
        credentials: ProviderCredentials | None = None,
        *,
        cursor: str | None = None,
    ) -> ModelCataloguePage:
        if credentials is None:
            return ModelCataloguePage(provider="gemini", models=[])
        try:
            client = self._build_client(credentials.api_key.get_secret_value())
            raw_models = await asyncio.to_thread(lambda: list(client.models.list()))
            normalized = [m for r in raw_models if (m := _normalize_gemini_model(r)) is not None]
            return ModelCataloguePage(provider="gemini", models=normalized, total_count=len(normalized))
        except Exception as exc:
            raise _map_gemini_error(exc) from exc

    async def get_model(
        self,
        model_id: str,
        credentials: ProviderCredentials | None = None,
    ) -> NormalizedModel | None:
        if credentials is None:
            return None
        try:
            client = self._build_client(credentials.api_key.get_secret_value())
            name = model_id if model_id.startswith("models/") else f"models/{model_id}"
            raw = await asyncio.to_thread(client.models.get, model=name)
            return _normalize_gemini_model(raw)
        except Exception as exc:
            err = _map_gemini_error(exc, model_id=model_id)
            if err.category == AIErrorCategory.MODEL_NOT_FOUND:
                return None
            raise err from exc

    def _build_config(self, request: NormalizedAIRequest, model_id: str) -> genai_types.GenerateContentConfig:
        cfg_kwargs: dict[str, Any] = {
            "max_output_tokens": request.max_output_tokens or 4096,
        }
        if request.temperature is not None:
            cfg_kwargs["temperature"] = request.temperature
        if request.system_instruction:
            cfg_kwargs["system_instruction"] = request.system_instruction
        if request.response_format in ("json", "json_schema"):
            cfg_kwargs["response_mime_type"] = "application/json"
            if request.json_schema:
                cfg_kwargs["response_schema"] = request.json_schema
        if "gemini-4" in model_id or "gemini-3" in model_id or "gemini-2.5" in model_id:
            cfg_kwargs["thinking_config"] = genai_types.ThinkingConfig(thinking_budget=0)
        return genai_types.GenerateContentConfig(**cfg_kwargs)

    async def generate(
        self,
        request: NormalizedAIRequest,
        credentials: ProviderCredentials,
        *,
        model_id: str,
    ) -> NormalizedAIResponse:
        t0 = time.perf_counter()
        client = self._build_client(credentials.api_key.get_secret_value())
        contents = "\n\n".join(m.content for m in request.messages) or ""
        config = self._build_config(request, model_id)
        try:
            resp = await asyncio.wait_for(
                asyncio.to_thread(
                    client.models.generate_content,
                    model=model_id,
                    contents=contents,
                    config=config,
                ),
                timeout=self._timeout_seconds,
            )
        except Exception as exc:
            raise _map_gemini_error(exc, model_id=model_id) from exc

        text = (getattr(resp, "text", None) or "").strip()
        structured: dict[str, Any] | list[Any] | None = None
        validation_status: str = "valid"
        if request.response_format in ("json", "json_schema"):
            try:
                structured = json.loads(_strip_json_fences(text))
            except json.JSONDecodeError as exc:
                raise AIHubError(
                    "Gemini returned malformed JSON for structured output.",
                    category=AIErrorCategory.STRUCTURED_OUTPUT_INVALID,
                    provider="gemini",
                    model_id=model_id,
                ) from exc

        um = getattr(resp, "usage_metadata", None)
        usage = TokenUsage(
            input_tokens=getattr(um, "prompt_token_count", None) if um else None,
            output_tokens=getattr(um, "candidates_token_count", None) if um else None,
            total_tokens=getattr(um, "total_token_count", None) if um else None,
        )
        return NormalizedAIResponse(
            request_id=request.request_id,
            task_id=request.task_id,
            provider="gemini",
            model_id=model_id,
            content=text,
            structured_output=structured,
            usage=usage,
            duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            validation_status=validation_status,  # type: ignore[arg-type]
        )

    async def stream(
        self,
        request: NormalizedAIRequest,
        credentials: ProviderCredentials,
        *,
        model_id: str,
    ) -> AsyncIterator[StreamEvent]:
        yield StreamEvent(
            type="started",
            request_id=request.request_id,
            provider="gemini",
            model_id=model_id,
        )
        client = self._build_client(credentials.api_key.get_secret_value())
        contents = "\n\n".join(m.content for m in request.messages) or ""
        config = self._build_config(request, model_id)
        try:
            chunks = await asyncio.to_thread(
                lambda: list(
                    client.models.generate_content_stream(
                        model=model_id,
                        contents=contents,
                        config=config,
                    )
                )
            )
            for chunk in chunks:
                delta = getattr(chunk, "text", None) or ""
                if delta:
                    yield StreamEvent(
                        type="delta",
                        request_id=request.request_id,
                        provider="gemini",
                        model_id=model_id,
                        content=delta,
                    )
            yield StreamEvent(
                type="completed",
                request_id=request.request_id,
                provider="gemini",
                model_id=model_id,
            )
        except Exception as exc:
            err = _map_gemini_error(exc, model_id=model_id)
            yield StreamEvent(
                type="failed",
                request_id=request.request_id,
                provider="gemini",
                model_id=model_id,
                error=err.message,
            )
