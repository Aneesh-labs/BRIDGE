"""Gemini Developer API adapter implementing BLOL's AIProvider interface."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import SecretStr

from ..bridge_language.errors import ProviderError
from ..bridge_language.providers import AIProvider
from .gemini_registry import (
    CredentialSource,
    GeminiModelRegistry,
    ModelFamily,
    ModelFamilyPolicy,
)
from .prompts import GroundingMode, build_operation_prompt

logger = logging.getLogger("bridge.ai.gemini")


@dataclass(frozen=True)
class ProviderCallMetadata:
    model_id: str
    model_family: ModelFamily
    prompt_id: str
    prompt_version: str
    grounding_mode: GroundingMode
    input_tokens: int | None
    output_tokens: int | None
    duration_ms: float


def _redact(text: str, secret: str) -> str:
    if secret and secret in text:
        return text.replace(secret, "[REDACTED]")
    return text


def _extract_tokens(response: Any) -> tuple[int | None, int | None]:
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return None, None
    return (
        getattr(usage, "prompt_token_count", None),
        getattr(usage, "candidates_token_count", None),
    )


def _check_safety_or_empty(response: Any, operation: str) -> str:
    feedback = getattr(response, "prompt_feedback", None)
    if feedback is not None and getattr(feedback, "block_reason", None):
        raise ProviderError(
            f"Gemini blocked prompt for {operation} ({feedback.block_reason}).",
            code="BLOL-A007",
            operation=operation,
        )
    candidates = getattr(response, "candidates", None) or ()
    if candidates:
        finish = str(getattr(candidates[0], "finish_reason", "") or "").upper()
        if "SAFETY" in finish or "RECITATION" in finish:
            raise ProviderError(
                f"Gemini response blocked for {operation} ({finish}).",
                code="BLOL-A007",
                operation=operation,
            )
    raw_text = getattr(response, "text", None) or ""
    if not raw_text.strip():
        raise ProviderError(
            f"Gemini returned an empty response for {operation}.",
            code="BLOL-A007",
            operation=operation,
        )
    return raw_text


class GeminiAIProvider(AIProvider):
    """Server-side Gemini Developer API provider using `google-genai`."""

    def __init__(
        self,
        *,
        api_key: SecretStr | str | None,
        credential_source: CredentialSource = "bridge_managed",
        preferred_model: str | None = None,
        family_policy: ModelFamilyPolicy = "any_compatible",
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        max_output_tokens: int = 2048,
        grounding_mode: GroundingMode | None = None,
        registry: GeminiModelRegistry | None = None,
        client: Any | None = None,
    ) -> None:
        raw_key = (
            api_key.get_secret_value()
            if isinstance(api_key, SecretStr)
            else (api_key or "")
        ).strip()
        if not raw_key:
            raise ProviderError(
                "Gemini API key is not configured.",
                code="BLOL-A004",
            )
        self._secret_key = raw_key
        self.credential_source = credential_source
        self._preferred_model = preferred_model
        self._family_policy: ModelFamilyPolicy = family_policy
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._max_output_tokens = max_output_tokens
        self._grounding_mode = grounding_mode
        self.registry = registry or GeminiModelRegistry()
        self.last_metadata: ProviderCallMetadata | None = None
        self._client = client or genai.Client(
            api_key=raw_key,
            http_options=genai_types.HttpOptions(timeout=int(timeout_seconds * 1000)),
        )

    @property
    def provider_name(self) -> str:
        return f"gemini_{self.credential_source}"

    def discover(self) -> list[str]:
        models = self.registry.discover_models(self._client)
        return [m.model_id for m in models]

    def _prepare_request(
        self,
        operation: str,
        task_input: dict[str, Any],
        required_capabilities: tuple[str, ...],
    ) -> tuple[Any, Any, genai_types.GenerateContentConfig]:
        if not self.registry.list_models():
            self.registry.discover_models(self._client)

        selected = self.registry.select_model(
            required_capabilities=required_capabilities,
            preferred_model=self._preferred_model,
            family_policy=self._family_policy,
        )
        built = build_operation_prompt(
            operation,
            task_input,
            grounding_mode=self._grounding_mode,
        )
        config = genai_types.GenerateContentConfig(
            system_instruction=built.system_instruction,
            response_mime_type="application/json",
            max_output_tokens=self._max_output_tokens,
        )
        return selected, built, config

    def _parse_response(
        self,
        response: Any,
        *,
        operation: str,
        selected: Any,
        built: Any,
        started: float,
    ) -> tuple[dict[str, Any], str]:
        raw_text = _check_safety_or_empty(response, operation)
        parsed = json.loads(raw_text)
        if not isinstance(parsed, dict):
            raise ProviderError(
                f"Gemini returned non-object JSON for {operation}.",
                code="BLOL-A005",
                operation=operation,
            )
        in_tok, out_tok = _extract_tokens(response)
        self.last_metadata = ProviderCallMetadata(
            model_id=selected.model_id,
            model_family=selected.model_family,
            prompt_id=built.prompt_id,
            prompt_version=built.prompt_version,
            grounding_mode=built.grounding_mode,
            input_tokens=in_tok,
            output_tokens=out_tok,
            duration_ms=round((time.perf_counter() - started) * 1000.0, 2),
        )
        return parsed, selected.model_id

    def generate_structured(
        self,
        *,
        operation: str,
        task_input: dict[str, Any],
        required_capabilities: tuple[str, ...],
    ) -> tuple[dict[str, Any], str]:
        selected, built, config = self._prepare_request(
            operation, task_input, required_capabilities
        )
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            started = time.perf_counter()
            try:
                response = self._client.models.generate_content(
                    model=selected.model_id,
                    contents=built.user_prompt,
                    config=config,
                )
                return self._parse_response(
                    response,
                    operation=operation,
                    selected=selected,
                    built=built,
                    started=started,
                )
            except ProviderError:
                raise
            except genai_errors.APIError as exc:
                last_exc = exc
                if self._should_retry_api_error(exc, attempt, operation):
                    time.sleep(0.1 * (attempt + 1))
                    continue
            except TimeoutError as exc:
                last_exc = exc
                if attempt < self._max_retries:
                    continue
                raise ProviderError(
                    f"Gemini request timed out during {operation}.",
                    code="BLOL-A002",
                    operation=operation,
                ) from exc
            except json.JSONDecodeError as exc:
                raise ProviderError(
                    f"Gemini returned invalid JSON for {operation}.",
                    code="BLOL-A005",
                    operation=operation,
                ) from exc
            except Exception as exc:
                safe_msg = _redact(str(exc), self._secret_key)
                logger.warning("Gemini call failed (%s): %s", type(exc).__name__, safe_msg)
                raise ProviderError(
                    f"Gemini provider error ({type(exc).__name__}).",
                    code="BLOL-A001",
                    operation=operation,
                ) from exc

        raise ProviderError(
            f"Gemini request failed after retries ({type(last_exc).__name__}).",
            code="BLOL-A001",
            operation=operation,
        )

    async def agenerate_structured(
        self,
        *,
        operation: str,
        task_input: dict[str, Any],
        required_capabilities: tuple[str, ...],
    ) -> tuple[dict[str, Any], str]:
        """Non-blocking async generation using `client.aio.models.generate_content`."""
        selected, built, config = self._prepare_request(
            operation, task_input, required_capabilities
        )
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            started = time.perf_counter()
            try:
                response = await self._client.aio.models.generate_content(
                    model=selected.model_id,
                    contents=built.user_prompt,
                    config=config,
                )
                return self._parse_response(
                    response,
                    operation=operation,
                    selected=selected,
                    built=built,
                    started=started,
                )
            except ProviderError:
                raise
            except genai_errors.APIError as exc:
                last_exc = exc
                if self._should_retry_api_error(exc, attempt, operation):
                    await asyncio.sleep(0.1 * (attempt + 1))
                    continue
            except TimeoutError as exc:
                last_exc = exc
                if attempt < self._max_retries:
                    continue
                raise ProviderError(
                    f"Gemini request timed out during {operation}.",
                    code="BLOL-A002",
                    operation=operation,
                ) from exc
            except json.JSONDecodeError as exc:
                raise ProviderError(
                    f"Gemini returned invalid JSON for {operation}.",
                    code="BLOL-A005",
                    operation=operation,
                ) from exc
            except Exception as exc:
                safe_msg = _redact(str(exc), self._secret_key)
                logger.warning("Gemini async call failed (%s): %s", type(exc).__name__, safe_msg)
                raise ProviderError(
                    f"Gemini provider error ({type(exc).__name__}).",
                    code="BLOL-A001",
                    operation=operation,
                ) from exc

        raise ProviderError(
            f"Gemini async request failed after retries ({type(last_exc).__name__}).",
            code="BLOL-A001",
            operation=operation,
        )

    def _should_retry_api_error(
        self, exc: genai_errors.APIError, attempt: int, operation: str
    ) -> bool:
        status_code = getattr(exc, "code", None)
        safe_msg = _redact(str(exc), self._secret_key)
        if status_code in {401, 403}:
            raise ProviderError(
                "Gemini authentication failed.",
                code="BLOL-A004",
                operation=operation,
            ) from exc
        if status_code == 429:
            if attempt < self._max_retries:
                return True
            raise ProviderError(
                "Gemini rate limit or quota exceeded.",
                code="BLOL-A006",
                operation=operation,
            ) from exc
        if status_code in {500, 502, 503, 504} and attempt < self._max_retries:
            return True
        raise ProviderError(
            f"Gemini API error: {safe_msg}",
            code="BLOL-A001",
            operation=operation,
        ) from exc
