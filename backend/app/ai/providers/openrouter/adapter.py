"""OpenRouter gateway API adapter implementing AIProviderAdapter via async httpx."""

from __future__ import annotations

import json
import time
from typing import Any, AsyncIterator

import httpx

from ...catalogue.normalizer import normalize_openrouter_pricing
from ...domain import (
    AIErrorCategory,
    AIHubError,
    AvailabilityStatus,
    CapabilitySupport,
    CredentialValidationResult,
    LifecycleStatus,
    ModelCapabilities,
    ModelCataloguePage,
    NormalizedAIRequest,
    NormalizedAIResponse,
    NormalizedModel,
    ProviderCredentials,
    ProviderId,
    StreamEvent,
    TokenUsage,
)

OPENROUTER_API_BASE = "https://openrouter.ai/api/v1"


def _map_openrouter_error(
    status_code: int,
    body: dict[str, Any] | None = None,
    *,
    model_id: str | None = None,
) -> AIHubError:
    err_msg = str(((body or {}).get("error") or {}).get("message") or "")
    if status_code == 401:
        return AIHubError(
            "OpenRouter API key is invalid or revoked.",
            category=AIErrorCategory.INVALID_API_KEY,
            provider="openrouter",
            model_id=model_id,
            status_code=401,
        )
    if status_code == 402:
        return AIHubError(
            "OpenRouter account has insufficient credits.",
            category=AIErrorCategory.INSUFFICIENT_QUOTA,
            provider="openrouter",
            model_id=model_id,
            status_code=402,
        )
    if status_code == 404:
        return AIHubError(
            f"OpenRouter model '{model_id}' was not found.",
            category=AIErrorCategory.MODEL_NOT_FOUND,
            provider="openrouter",
            model_id=model_id,
            status_code=404,
        )
    if status_code == 429:
        return AIHubError(
            "OpenRouter rate limit exceeded.",
            category=AIErrorCategory.RATE_LIMIT,
            provider="openrouter",
            model_id=model_id,
            status_code=429,
        )
    if status_code == 400:
        return AIHubError(
            f"Invalid OpenRouter request: {err_msg[:200]}",
            category=AIErrorCategory.INVALID_REQUEST,
            provider="openrouter",
            model_id=model_id,
            status_code=400,
        )
    if status_code >= 500:
        return AIHubError(
            "OpenRouter upstream service error.",
            category=AIErrorCategory.SERVER_ERROR,
            provider="openrouter",
            model_id=model_id,
            status_code=status_code,
        )
    return AIHubError(
        f"OpenRouter error ({status_code}).",
        category=AIErrorCategory.UNKNOWN,
        provider="openrouter",
        model_id=model_id,
        status_code=status_code,
    )


def _normalize_openrouter_model(raw: dict[str, Any]) -> NormalizedModel | None:
    model_id = str(raw.get("id") or "").strip()
    if not model_id:
        return None
    org = model_id.split("/", 1)[0] if "/" in model_id else "openrouter"
    arch = raw.get("architecture") or {}
    in_mods = list(arch.get("input_modalities") or ["text"])
    out_mods = list(arch.get("output_modalities") or ["text"])
    supported_params = {str(p).lower() for p in (raw.get("supported_parameters") or [])}

    pricing, free_status = normalize_openrouter_pricing(raw.get("pricing"))
    top_provider = raw.get("top_provider") or {}
    context_length = raw.get("context_length") or top_provider.get("context_length")
    max_output = top_provider.get("max_completion_tokens")

    has_vision = (
        CapabilitySupport.SUPPORTED
        if "image" in [m.lower() for m in in_mods]
        else CapabilitySupport.UNSUPPORTED
    )
    structured_sup = (
        CapabilitySupport.SUPPORTED
        if "response_format" in supported_params or "structured_outputs" in supported_params
        else CapabilitySupport.UNKNOWN
    )
    json_schema_sup = (
        CapabilitySupport.SUPPORTED
        if "structured_outputs" in supported_params
        else CapabilitySupport.UNKNOWN
    )
    tools_sup = (
        CapabilitySupport.SUPPORTED
        if "tools" in supported_params
        else CapabilitySupport.UNKNOWN
    )
    reasoning_sup = (
        CapabilitySupport.SUPPORTED
        if "reasoning" in supported_params or "include_reasoning" in supported_params
        else CapabilitySupport.UNKNOWN
    )

    return NormalizedModel(
        provider="openrouter",
        model_id=model_id,
        display_name=str(raw.get("name") or model_id),
        description=raw.get("description"),
        model_organization=org,
        context_window=int(context_length) if isinstance(context_length, int) else None,
        maximum_output_tokens=int(max_output) if isinstance(max_output, int) else None,
        input_modalities=in_mods,
        output_modalities=out_mods,
        capabilities=ModelCapabilities(
            vision=has_vision,
            structured_output=structured_sup,
            json_schema=json_schema_sup,
            tool_calling=tools_sup,
            streaming=CapabilitySupport.SUPPORTED,
            reasoning_controls=reasoning_sup,
            source="openrouter_catalogue",
            confidence="high" if supported_params else "medium",
        ),
        pricing=pricing,
        free_status=free_status,
        availability=AvailabilityStatus.LISTED,
        lifecycle=LifecycleStatus.ACTIVE,
    )


class OpenRouterAdapter:
    """Adapter for OpenRouter multi-model gateway API."""

    provider_id: ProviderId = "openrouter"

    def __init__(
        self,
        *,
        base_url: str = OPENROUTER_API_BASE,
        timeout_seconds: float = 45.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._transport = transport

    def _headers(self, api_key: str | None = None) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "HTTP-Referer": "https://aneeshbridge.vercel.app",
            "X-Title": "BRIDGE Learning Platform",
        }
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        return headers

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
                    "/auth/key",
                    headers=self._headers(credentials.api_key.get_secret_value()),
                )
            if resp.status_code == 200:
                return CredentialValidationResult(
                    valid=True,
                    provider="openrouter",
                    status="connected",
                    message="Verified OpenRouter key via /api/v1/auth/key.",
                    checked_endpoint="GET /api/v1/auth/key",
                )
            body = resp.json() if resp.content else {}
            err = _map_openrouter_error(resp.status_code, body)
            status = "rate_limited" if err.category == AIErrorCategory.RATE_LIMIT else "invalid_credentials"
            return CredentialValidationResult(
                valid=False,
                provider="openrouter",
                status=status,
                message=err.message,
                checked_endpoint="GET /api/v1/auth/key",
            )
        except httpx.TimeoutException:
            return CredentialValidationResult(
                valid=False,
                provider="openrouter",
                status="error",
                message="OpenRouter validation request timed out.",
                checked_endpoint="GET /api/v1/auth/key",
            )
        except Exception:
            return CredentialValidationResult(
                valid=False,
                provider="openrouter",
                status="error",
                message="Unable to reach OpenRouter API.",
                checked_endpoint="GET /api/v1/auth/key",
            )

    async def list_models(
        self,
        credentials: ProviderCredentials | None = None,
        *,
        cursor: str | None = None,
    ) -> ModelCataloguePage:
        api_key = credentials.api_key.get_secret_value() if credentials else None
        try:
            async with self._client() as client:
                resp = await client.get("/models", headers=self._headers(api_key))
        except httpx.TimeoutException as exc:
            raise AIHubError(
                "OpenRouter model listing timed out.",
                category=AIErrorCategory.TIMEOUT,
                provider="openrouter",
            ) from exc
        except httpx.HTTPError as exc:
            raise AIHubError(
                "Network error reaching OpenRouter.",
                category=AIErrorCategory.NETWORK_ERROR,
                provider="openrouter",
            ) from exc

        body = resp.json() if resp.content else {}
        if resp.status_code != 200:
            raise _map_openrouter_error(resp.status_code, body)

        raw_list = body.get("data") or []
        models = [m for r in raw_list if (m := _normalize_openrouter_model(r)) is not None]
        return ModelCataloguePage(provider="openrouter", models=models, total_count=len(models))

    async def get_model(
        self,
        model_id: str,
        credentials: ProviderCredentials | None = None,
    ) -> NormalizedModel | None:
        page = await self.list_models(credentials)
        for m in page.models:
            if m.model_id == model_id:
                return m
        return None

    async def generate(
        self,
        request: NormalizedAIRequest,
        credentials: ProviderCredentials,
        *,
        model_id: str,
    ) -> NormalizedAIResponse:
        t0 = time.perf_counter()
        messages: list[dict[str, Any]] = []
        if request.system_instruction:
            messages.append({"role": "system", "content": request.system_instruction})
        for m in request.messages:
            messages.append({"role": m.role, "content": m.content})

        payload: dict[str, Any] = {
            "model": model_id,
            "messages": messages,
            "max_tokens": request.max_output_tokens or 4096,
        }
        if request.temperature is not None:
            payload["temperature"] = request.temperature
        if request.response_format == "json":
            payload["response_format"] = {"type": "json_object"}
        elif request.response_format == "json_schema" and request.json_schema:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "bridge_output", "strict": True, "schema": request.json_schema},
            }

        try:
            async with self._client() as client:
                resp = await client.post(
                    "/chat/completions",
                    json=payload,
                    headers=self._headers(credentials.api_key.get_secret_value()),
                )
        except httpx.TimeoutException as exc:
            raise AIHubError(
                "OpenRouter request timed out.",
                category=AIErrorCategory.TIMEOUT,
                provider="openrouter",
                model_id=model_id,
            ) from exc
        except httpx.HTTPError as exc:
            raise AIHubError(
                "Network error calling OpenRouter.",
                category=AIErrorCategory.NETWORK_ERROR,
                provider="openrouter",
                model_id=model_id,
            ) from exc

        body = resp.json() if resp.content else {}
        if resp.status_code != 200:
            raise _map_openrouter_error(resp.status_code, body, model_id=model_id)

        choices = body.get("choices") or []
        if not choices:
            raise AIHubError(
                "OpenRouter returned an empty response.",
                category=AIErrorCategory.MALFORMED_RESPONSE,
                provider="openrouter",
                model_id=model_id,
            )
        choice = choices[0]
        text = ((choice.get("message") or {}).get("content") or "").strip()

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
                    "OpenRouter returned malformed JSON for structured output.",
                    category=AIErrorCategory.STRUCTURED_OUTPUT_INVALID,
                    provider="openrouter",
                    model_id=model_id,
                ) from exc

        usage_raw = body.get("usage") or {}
        return NormalizedAIResponse(
            request_id=request.request_id,
            task_id=request.task_id,
            provider="openrouter",
            model_id=str(body.get("model") or model_id),
            content=text,
            structured_output=structured,
            finish_reason=choice.get("finish_reason"),
            usage=TokenUsage(
                input_tokens=usage_raw.get("prompt_tokens"),
                output_tokens=usage_raw.get("completion_tokens"),
                total_tokens=usage_raw.get("total_tokens"),
                provider_reported_cost_usd=usage_raw.get("cost"),
            ),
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
            provider="openrouter",
            model_id=model_id,
        )
        messages = []
        if request.system_instruction:
            messages.append({"role": "system", "content": request.system_instruction})
        for m in request.messages:
            messages.append({"role": m.role, "content": m.content})
        payload: dict[str, Any] = {
            "model": model_id,
            "messages": messages,
            "max_tokens": request.max_output_tokens or 4096,
            "stream": True,
        }
        try:
            async with self._client() as client:
                async with client.stream(
                    "POST",
                    "/chat/completions",
                    json=payload,
                    headers=self._headers(credentials.api_key.get_secret_value()),
                ) as resp:
                    if resp.status_code != 200:
                        raw_err = await resp.aread()
                        body = json.loads(raw_err) if raw_err else {}
                        err = _map_openrouter_error(resp.status_code, body, model_id=model_id)
                        yield StreamEvent(
                            type="failed",
                            request_id=request.request_id,
                            provider="openrouter",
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
                        choices = ev.get("choices") or []
                        if choices:
                            delta = ((choices[0].get("delta") or {}).get("content") or "")
                            if delta:
                                yield StreamEvent(
                                    type="delta",
                                    request_id=request.request_id,
                                    provider="openrouter",
                                    model_id=model_id,
                                    content=delta,
                                )
            yield StreamEvent(
                type="completed",
                request_id=request.request_id,
                provider="openrouter",
                model_id=model_id,
            )
        except Exception as exc:
            yield StreamEvent(
                type="failed",
                request_id=request.request_id,
                provider="openrouter",
                model_id=model_id,
                error=str(exc)[:200],
            )
