"""Anthropic Claude API adapter implementing AIProviderAdapter via async httpx."""

from __future__ import annotations

import json
import time
from typing import Any, AsyncIterator

import httpx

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

ANTHROPIC_API_BASE = "https://api.anthropic.com/v1"
ANTHROPIC_API_VERSION = "2023-06-01"


def _map_anthropic_http_error(
    status_code: int,
    body: dict[str, Any] | None = None,
    *,
    model_id: str | None = None,
) -> AIHubError:
    err_type = str(((body or {}).get("error") or {}).get("type") or "").lower()
    err_msg = str(((body or {}).get("error") or {}).get("message") or "")
    if status_code == 401:
        return AIHubError(
            "Anthropic API key is invalid or revoked.",
            category=AIErrorCategory.INVALID_API_KEY,
            provider="anthropic",
            model_id=model_id,
            status_code=401,
        )
    if status_code == 403:
        return AIHubError(
            "Anthropic API key lacks permission for this resource.",
            category=AIErrorCategory.BILLING_RESTRICTION,
            provider="anthropic",
            model_id=model_id,
            status_code=403,
        )
    if status_code == 404 or err_type == "not_found_error":
        return AIHubError(
            f"Anthropic model '{model_id}' was not found.",
            category=AIErrorCategory.MODEL_NOT_FOUND,
            provider="anthropic",
            model_id=model_id,
            status_code=404,
        )
    if status_code == 429 or err_type == "rate_limit_error":
        return AIHubError(
            "Anthropic rate limit or quota exceeded.",
            category=AIErrorCategory.RATE_LIMIT,
            provider="anthropic",
            model_id=model_id,
            status_code=429,
        )
    if status_code == 400:
        cat = AIErrorCategory.CONTEXT_TOO_LONG if "token" in err_msg.lower() else AIErrorCategory.INVALID_REQUEST
        return AIHubError(
            f"Invalid Anthropic request: {err_msg[:200]}",
            category=cat,
            provider="anthropic",
            model_id=model_id,
            status_code=400,
        )
    if status_code >= 500:
        return AIHubError(
            "Anthropic service temporarily unavailable.",
            category=AIErrorCategory.SERVER_ERROR,
            provider="anthropic",
            model_id=model_id,
            status_code=status_code,
        )
    return AIHubError(
        f"Anthropic error ({status_code}).",
        category=AIErrorCategory.UNKNOWN,
        provider="anthropic",
        model_id=model_id,
        status_code=status_code,
    )


def _normalize_anthropic_model(raw: dict[str, Any]) -> NormalizedModel | None:
    model_id = str(raw.get("id") or "").strip()
    if not model_id:
        return None
    display_name = str(raw.get("display_name") or model_id)
    max_input = raw.get("max_input_tokens")
    max_output = raw.get("max_tokens") or raw.get("max_output_tokens")

    lifecycle = LifecycleStatus.ACTIVE
    availability = AvailabilityStatus.LISTED
    deprecation_date: str | None = None
    if raw.get("deprecated_at") or raw.get("status") == "deprecated":
        lifecycle = LifecycleStatus.DEPRECATED
        availability = AvailabilityStatus.DEPRECATED
        deprecation_date = str(raw.get("deprecated_at") or "") or None
    elif raw.get("retired_at") or raw.get("status") == "retired":
        lifecycle = LifecycleStatus.RETIRED
        availability = AvailabilityStatus.RETIRED

    return NormalizedModel(
        provider="anthropic",
        model_id=model_id,
        display_name=display_name,
        model_organization="anthropic",
        context_window=int(max_input) if isinstance(max_input, int) else 200000,
        maximum_output_tokens=int(max_output) if isinstance(max_output, int) else None,
        input_modalities=["text", "image"],
        output_modalities=["text"],
        capabilities=ModelCapabilities(
            vision=CapabilitySupport.SUPPORTED,
            structured_output=CapabilitySupport.SUPPORTED,
            json_schema=CapabilitySupport.SUPPORTED,
            tool_calling=CapabilitySupport.SUPPORTED,
            streaming=CapabilitySupport.SUPPORTED,
            reasoning_controls=CapabilitySupport.SUPPORTED if "claude-3-7" in model_id or "claude-4" in model_id or "sonnet-4" in model_id or "opus-4" in model_id else CapabilitySupport.UNKNOWN,
            source="anthropic_models_api",
            confidence="medium",
        ),
        pricing=PricingInfo(source="anthropic_catalogue", currency="USD"),
        free_status=FreeStatus.PAID,
        availability=availability,
        lifecycle=lifecycle,
        deprecation_date=deprecation_date,
        raw_metadata={"created_at": raw.get("created_at")},
    )


class AnthropicAdapter:
    """Adapter for Anthropic Claude API."""

    provider_id: ProviderId = "anthropic"

    def __init__(
        self,
        *,
        base_url: str = ANTHROPIC_API_BASE,
        api_version: str = ANTHROPIC_API_VERSION,
        timeout_seconds: float = 45.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_version = api_version
        self._timeout = timeout_seconds
        self._transport = transport

    def _headers(self, api_key: str) -> dict[str, str]:
        return {
            "x-api-key": api_key,
            "anthropic-version": self._api_version,
            "content-type": "application/json",
        }

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self._base_url,
            timeout=self._timeout,
            transport=self._transport,
        )

    async def validate_credentials(
        self,
        credentials: ProviderCredentials,
    ) -> CredentialValidationResult:
        try:
            async with self._client() as client:
                resp = await client.get(
                    "/models",
                    params={"limit": 1},
                    headers=self._headers(credentials.api_key.get_secret_value()),
                )
            if resp.status_code == 200:
                return CredentialValidationResult(
                    valid=True,
                    provider="anthropic",
                    status="connected",
                    message="Verified Anthropic API access via /v1/models.",
                    checked_endpoint="GET /v1/models",
                )
            body = resp.json() if resp.content else {}
            err = _map_anthropic_http_error(resp.status_code, body)
            status = "rate_limited" if err.category == AIErrorCategory.RATE_LIMIT else "invalid_credentials"
            return CredentialValidationResult(
                valid=False,
                provider="anthropic",
                status=status,
                message=err.message,
                checked_endpoint="GET /v1/models",
            )
        except httpx.TimeoutException:
            return CredentialValidationResult(
                valid=False,
                provider="anthropic",
                status="error",
                message="Anthropic validation request timed out.",
                checked_endpoint="GET /v1/models",
            )
        except Exception:
            return CredentialValidationResult(
                valid=False,
                provider="anthropic",
                status="error",
                message="Unable to reach Anthropic API.",
                checked_endpoint="GET /v1/models",
            )

    async def list_models(
        self,
        credentials: ProviderCredentials | None = None,
        *,
        cursor: str | None = None,
    ) -> ModelCataloguePage:
        if credentials is None:
            return ModelCataloguePage(provider="anthropic", models=[])
        params: dict[str, Any] = {"limit": 100}
        if cursor:
            params["after_id"] = cursor
        try:
            async with self._client() as client:
                resp = await client.get(
                    "/models",
                    params=params,
                    headers=self._headers(credentials.api_key.get_secret_value()),
                )
        except httpx.TimeoutException as exc:
            raise AIHubError(
                "Anthropic model listing timed out.",
                category=AIErrorCategory.TIMEOUT,
                provider="anthropic",
            ) from exc
        except httpx.HTTPError as exc:
            raise AIHubError(
                "Network error reaching Anthropic.",
                category=AIErrorCategory.NETWORK_ERROR,
                provider="anthropic",
            ) from exc

        body = resp.json() if resp.content else {}
        if resp.status_code != 200:
            raise _map_anthropic_http_error(resp.status_code, body)

        raw_list = body.get("data") or []
        models = [m for r in raw_list if (m := _normalize_anthropic_model(r)) is not None]
        next_cursor = body.get("last_id") if body.get("has_more") else None
        return ModelCataloguePage(provider="anthropic", models=models, next_cursor=next_cursor)

    async def get_model(
        self,
        model_id: str,
        credentials: ProviderCredentials | None = None,
    ) -> NormalizedModel | None:
        if credentials is None:
            return None
        async with self._client() as client:
            resp = await client.get(
                f"/models/{model_id}",
                headers=self._headers(credentials.api_key.get_secret_value()),
            )
        if resp.status_code == 404:
            return None
        body = resp.json() if resp.content else {}
        if resp.status_code != 200:
            raise _map_anthropic_http_error(resp.status_code, body, model_id=model_id)
        return _normalize_anthropic_model(body)

    async def generate(
        self,
        request: NormalizedAIRequest,
        credentials: ProviderCredentials,
        *,
        model_id: str,
    ) -> NormalizedAIResponse:
        t0 = time.perf_counter()
        system_parts = [request.system_instruction] if request.system_instruction else []
        if request.response_format in ("json", "json_schema"):
            system_parts.append(
                "Respond ONLY with valid JSON matching the requested schema. No markdown fences."
            )

        messages = [
            {"role": "assistant" if m.role == "assistant" else "user", "content": m.content}
            for m in request.messages
        ]
        payload: dict[str, Any] = {
            "model": model_id,
            "max_tokens": request.max_output_tokens or 4096,
            "messages": messages,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)
        if request.temperature is not None:
            payload["temperature"] = request.temperature

        try:
            async with self._client() as client:
                resp = await client.post(
                    "/messages",
                    json=payload,
                    headers=self._headers(credentials.api_key.get_secret_value()),
                )
        except httpx.TimeoutException as exc:
            raise AIHubError(
                "Anthropic request timed out.",
                category=AIErrorCategory.TIMEOUT,
                provider="anthropic",
                model_id=model_id,
            ) from exc
        except httpx.HTTPError as exc:
            raise AIHubError(
                "Network error calling Anthropic.",
                category=AIErrorCategory.NETWORK_ERROR,
                provider="anthropic",
                model_id=model_id,
            ) from exc

        body = resp.json() if resp.content else {}
        if resp.status_code != 200:
            raise _map_anthropic_http_error(resp.status_code, body, model_id=model_id)

        text_blocks = [
            b.get("text", "")
            for b in (body.get("content") or [])
            if isinstance(b, dict) and b.get("type") == "text"
        ]
        text = "\n".join(text_blocks).strip()

        structured: dict[str, Any] | list[Any] | None = None
        if request.response_format in ("json", "json_schema"):
            cleaned = text
            if cleaned.startswith("```"):
                lines = cleaned.splitlines()[1:]
                if lines and lines[-1].strip() == "```":
                    lines = lines[:-1]
                cleaned = "\n".join(lines).strip()
            try:
                structured = json.loads(cleaned)
            except json.JSONDecodeError as exc:
                raise AIHubError(
                    "Anthropic returned malformed JSON for structured output.",
                    category=AIErrorCategory.STRUCTURED_OUTPUT_INVALID,
                    provider="anthropic",
                    model_id=model_id,
                ) from exc

        usage_raw = body.get("usage") or {}
        in_tok = usage_raw.get("input_tokens")
        out_tok = usage_raw.get("output_tokens")
        total = (in_tok + out_tok) if isinstance(in_tok, int) and isinstance(out_tok, int) else None
        return NormalizedAIResponse(
            request_id=request.request_id,
            task_id=request.task_id,
            provider="anthropic",
            model_id=str(body.get("model") or model_id),
            content=text,
            structured_output=structured,
            finish_reason=body.get("stop_reason"),
            usage=TokenUsage(input_tokens=in_tok, output_tokens=out_tok, total_tokens=total),
            provider_request_id=body.get("id"),
            duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            validation_status="valid",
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
            provider="anthropic",
            model_id=model_id,
        )
        payload: dict[str, Any] = {
            "model": model_id,
            "max_tokens": request.max_output_tokens or 4096,
            "stream": True,
            "messages": [
                {"role": "assistant" if m.role == "assistant" else "user", "content": m.content}
                for m in request.messages
            ],
        }
        if request.system_instruction:
            payload["system"] = request.system_instruction
        try:
            async with self._client() as client:
                async with client.stream(
                    "POST",
                    "/messages",
                    json=payload,
                    headers=self._headers(credentials.api_key.get_secret_value()),
                ) as resp:
                    if resp.status_code != 200:
                        raw_err = await resp.aread()
                        body = json.loads(raw_err) if raw_err else {}
                        err = _map_anthropic_http_error(resp.status_code, body, model_id=model_id)
                        yield StreamEvent(
                            type="failed",
                            request_id=request.request_id,
                            provider="anthropic",
                            model_id=model_id,
                            error=err.message,
                        )
                        return
                    async for line in resp.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        data_str = line[6:].strip()
                        if not data_str or data_str == "[DONE]":
                            continue
                        ev = json.loads(data_str)
                        if ev.get("type") == "content_block_delta":
                            delta_text = (ev.get("delta") or {}).get("text") or ""
                            if delta_text:
                                yield StreamEvent(
                                    type="delta",
                                    request_id=request.request_id,
                                    provider="anthropic",
                                    model_id=model_id,
                                    content=delta_text,
                                )
            yield StreamEvent(
                type="completed",
                request_id=request.request_id,
                provider="anthropic",
                model_id=model_id,
            )
        except Exception as exc:
            yield StreamEvent(
                type="failed",
                request_id=request.request_id,
                provider="anthropic",
                model_id=model_id,
                error=str(exc)[:200],
            )
