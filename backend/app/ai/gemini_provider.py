"""Gemini Developer API adapter with qualification, fallback, and circuit breaker."""

from __future__ import annotations

import asyncio
import json
import logging
import random
import re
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
    DiscoveredModel,
    GeminiModelRegistry,
    ModelFamily,
    ModelFamilyPolicy,
    get_shared_gemini_registry,
)
from .prompts import GroundingMode, build_operation_prompt

logger = logging.getLogger("bridge.ai.gemini")


@dataclass(frozen=True)
class ProviderCallMetadata:
    requested_model: str | None
    model_id: str
    model_family: ModelFamily
    prompt_id: str
    prompt_version: str
    grounding_mode: GroundingMode
    input_tokens: int | None
    output_tokens: int | None
    duration_ms: float
    fallback_attempted: bool = False
    fallback_reason: str | None = None
    attempts: int = 1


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


def _safe_json_loads(raw_text: str) -> Any:
    """Parse JSON and repair unescaped LaTeX backslashes if needed."""
    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        repaired = re.sub(r'\\(?!["\\/bfnrtu])', r"\\\\", raw_text)
        return json.loads(repaired)


def _backoff_delay(reason: str, attempt: int) -> float:
    """Exponential backoff with jitter; longer wait for 429 rate limits."""
    jitter = random.uniform(0.05, 0.45)
    if "429" in reason or "RATE_LIMIT" in reason:
        return min(6.0, 1.5 * (2**attempt) + jitter)
    return min(2.0, 0.35 * (2**attempt) + jitter)


class GeminiAIProvider(AIProvider):
    """Server-side Gemini Developer API provider with automatic fallback."""

    def __init__(
        self,
        *,
        api_key: SecretStr | str | None,
        credential_source: CredentialSource = "bridge_managed",
        preferred_model: str | None = None,
        family_policy: ModelFamilyPolicy = "gemini_only",
        timeout_seconds: float = 30.0,
        max_retries: int = 1,
        max_fallback_candidates: int = 4,
        max_output_tokens: int = 8192,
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
            raise ProviderError("Gemini API key is not configured.", code="BLOL-A004")

        self._secret_key = raw_key
        self.credential_source = credential_source
        self._preferred_model = preferred_model
        self._family_policy: ModelFamilyPolicy = family_policy
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._max_fallback_candidates = max_fallback_candidates
        self._max_output_tokens = max_output_tokens
        self._grounding_mode = grounding_mode
        self.registry = registry or (
            get_shared_gemini_registry(raw_key) if client is None else GeminiModelRegistry()
        )
        self.last_metadata: ProviderCallMetadata | None = None
        self._client = client or genai.Client(
            api_key=raw_key,
            http_options=genai_types.HttpOptions(timeout=int(timeout_seconds * 1000)),
        )

    @property
    def provider_name(self) -> str:
        return f"gemini_{self.credential_source}"

    def discover(self) -> list[str]:
        return [m.model_id for m in self.registry.discover_models(self._client)]

    def _get_candidates(
        self,
        required_capabilities: tuple[str, ...],
    ) -> list[DiscoveredModel]:
        if not self.registry.is_fresh():
            self.registry.discover_models(self._client)

        candidates = self.registry.get_ranked_candidates(
            required_capabilities=required_capabilities,
            family_policy=self._family_policy,
            preferred_model=self._preferred_model,
        )
        if not candidates:
            raise ProviderError(
                f"No eligible model available under policy={self._family_policy!r}.",
                code="BLOL-A003",
            )
        return candidates[: self._max_fallback_candidates]

    def _build_config_and_prompt(
        self, operation: str, task_input: dict[str, Any]
    ) -> tuple[Any, genai_types.GenerateContentConfig]:
        built = build_operation_prompt(
            operation,
            task_input,
            grounding_mode=self._grounding_mode,
        )
        config = genai_types.GenerateContentConfig(
            system_instruction=built.system_instruction,
            response_mime_type="application/json",
            max_output_tokens=self._max_output_tokens,
            thinking_config=genai_types.ThinkingConfig(thinking_budget=0),
        )
        return built, config

    def _parse_response(
        self,
        response: Any,
        *,
        operation: str,
        selected: DiscoveredModel,
        built: Any,
        started: float,
        fallback_attempted: bool,
        fallback_reason: str | None,
        attempts: int,
    ) -> tuple[dict[str, Any], str]:
        raw_text = _check_safety_or_empty(response, operation).strip()
        if raw_text.startswith("```"):
            lines = raw_text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            raw_text = "\n".join(lines).strip()
        parsed = _safe_json_loads(raw_text)
        if isinstance(parsed, list) and operation.upper() in {"CURATE_QUIZ_BATCH", "QUIZ"}:
            parsed = {"questions": parsed}
        if not isinstance(parsed, dict):
            raise ProviderError(
                f"Gemini returned non-object JSON for {operation}.",
                code="BLOL-A005",
                operation=operation,
            )
        duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
        in_tok, out_tok = _extract_tokens(response)
        self.registry.record_success(selected.model_id, duration_ms)
        self.last_metadata = ProviderCallMetadata(
            requested_model=self._preferred_model,
            model_id=selected.model_id,
            model_family=selected.model_family,
            prompt_id=built.prompt_id,
            prompt_version=built.prompt_version,
            grounding_mode=built.grounding_mode,
            input_tokens=in_tok,
            output_tokens=out_tok,
            duration_ms=duration_ms,
            fallback_attempted=fallback_attempted,
            fallback_reason=fallback_reason,
            attempts=attempts,
        )
        return parsed, selected.model_id

    def generate_structured(
        self,
        *,
        operation: str,
        task_input: dict[str, Any],
        required_capabilities: tuple[str, ...],
    ) -> tuple[dict[str, Any], str]:
        candidates = self._get_candidates(required_capabilities)
        built, config = self._build_config_and_prompt(operation, task_input)

        total_attempts = 0
        fallback_reason: str | None = None

        for cand_idx, selected in enumerate(candidates):
            for attempt in range(self._max_retries + 1):
                total_attempts += 1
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
                        fallback_attempted=cand_idx > 0,
                        fallback_reason=fallback_reason,
                        attempts=total_attempts,
                    )
                except ProviderError:
                    # Safety block (BLOL-A007) or non-object JSON: do NOT fallback
                    raise
                except genai_errors.APIError as exc:
                    action, reason = self._classify_api_error(exc, selected.model_id, operation)
                    if action == "fail_fast":
                        raise ProviderError(reason, code="BLOL-A004", operation=operation) from exc
                    if action == "fallback_immediately":
                        fallback_reason = reason
                        break
                    if attempt < self._max_retries:
                        time.sleep(_backoff_delay(reason, attempt))
                        continue
                    fallback_reason = reason
                    break
                except TimeoutError:
                    self.registry.record_failure(selected.model_id, "TimeoutError")
                    if attempt < self._max_retries:
                        continue
                    fallback_reason = "TimeoutError"
                    break
                except json.JSONDecodeError as exc:
                    raise ProviderError(
                        f"Gemini returned invalid JSON for {operation}.",
                        code="BLOL-A005",
                        operation=operation,
                    ) from exc
                except Exception as exc:
                    safe_msg = _redact(str(exc), self._secret_key)
                    logger.warning("Gemini call failed (%s): %s", type(exc).__name__, safe_msg)
                    self.registry.record_failure(selected.model_id, type(exc).__name__)
                    fallback_reason = type(exc).__name__
                    break

        raise ProviderError(
            f"All {len(candidates)} candidate model(s) failed for {operation} (last reason: {fallback_reason}).",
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
        """Non-blocking async generation with automatic fallback."""
        candidates = self._get_candidates(required_capabilities)
        built, config = self._build_config_and_prompt(operation, task_input)

        total_attempts = 0
        fallback_reason: str | None = None

        for cand_idx, selected in enumerate(candidates):
            for attempt in range(self._max_retries + 1):
                total_attempts += 1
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
                        fallback_attempted=cand_idx > 0,
                        fallback_reason=fallback_reason,
                        attempts=total_attempts,
                    )
                except ProviderError:
                    raise
                except genai_errors.APIError as exc:
                    action, reason = self._classify_api_error(exc, selected.model_id, operation)
                    if action == "fail_fast":
                        raise ProviderError(reason, code="BLOL-A004", operation=operation) from exc
                    if action == "fallback_immediately":
                        fallback_reason = reason
                        break
                    if attempt < self._max_retries:
                        await asyncio.sleep(_backoff_delay(reason, attempt))
                        continue
                    fallback_reason = reason
                    break
                except TimeoutError:
                    self.registry.record_failure(selected.model_id, "TimeoutError")
                    if attempt < self._max_retries:
                        continue
                    fallback_reason = "TimeoutError"
                    break
                except json.JSONDecodeError as exc:
                    raise ProviderError(
                        f"Gemini returned invalid JSON for {operation}.",
                        code="BLOL-A005",
                        operation=operation,
                    ) from exc
                except Exception as exc:
                    safe_msg = _redact(str(exc), self._secret_key)
                    logger.warning("Gemini async call failed (%s): %s", type(exc).__name__, safe_msg)
                    self.registry.record_failure(selected.model_id, type(exc).__name__)
                    fallback_reason = type(exc).__name__
                    break

        raise ProviderError(
            f"All {len(candidates)} candidate model(s) failed for {operation} (last reason: {fallback_reason}).",
            code="BLOL-A001",
            operation=operation,
        )

    def _classify_api_error(
        self, exc: genai_errors.APIError, model_id: str, operation: str
    ) -> tuple[str, str]:
        status_code = getattr(exc, "code", None)
        if status_code in {401, 403}:
            return "fail_fast", "Gemini authentication failed."
        if status_code == 400:
            return "fail_fast", f"Invalid Gemini request for {operation}."
        if status_code == 404:
            self.registry.record_failure(model_id, "404 NOT_FOUND", unavailable=True)
            return "fallback_immediately", "404 NOT_FOUND"
        if status_code == 429:
            self.registry.record_failure(model_id, "429 RATE_LIMIT")
            return "retry_then_fallback", "429 RATE_LIMIT"
        if status_code in {500, 502, 503, 504}:
            self.registry.record_failure(model_id, f"{status_code} SERVER_ERROR")
            return "retry_then_fallback", f"{status_code} SERVER_ERROR"
        safe_msg = _redact(str(exc), self._secret_key)
        return "fail_fast", f"Gemini API error: {safe_msg}"
