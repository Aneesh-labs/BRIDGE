"""Gemini Developer API adapter implementing BLOL's AIProvider interface."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import SecretStr

from ..bridge_language.errors import ProviderError
from ..bridge_language.providers import AIProvider
from .gemini_registry import CredentialSource, GeminiModelRegistry

logger = logging.getLogger("bridge.ai.gemini")


def _redact(text: str, secret: str) -> str:
    if secret and secret in text:
        return text.replace(secret, "[REDACTED]")
    return text


_OPERATION_SCHEMAS: dict[str, str] = {
    "EXPLAIN": '{"topic": str, "style": str, "depth": str, "summary": str, "sections": [str], "included_elements": [str], "grounded": bool}',
    "DEFINE": '{"term": str, "formal": bool, "definition": str, "prerequisites": [str], "examples": [str]}',
    "QUIZ": '{"source_label": str, "difficulty": str, "questions": [{"question_id": str, "question_type": "mcq"|"short_answer"|"numerical"|"true_false", "prompt": str, "options": [str], "correct_answer": str, "explanation": str}]}',
}


def _build_prompt(operation: str, task_input: dict[str, Any]) -> str:
    schema_hint = _OPERATION_SCHEMAS.get(operation, "{}")
    return (
        f"You are executing BRIDGE educational operation {operation}.\n"
        f"Return ONLY a single JSON object matching this schema: {schema_hint}\n"
        f"Task input:\n{json.dumps(task_input, default=str)}"
    )


class GeminiAIProvider(AIProvider):
    """Server-side Gemini Developer API provider using `google-genai`."""

    def __init__(
        self,
        *,
        api_key: SecretStr | str | None,
        credential_source: CredentialSource = "bridge_managed",
        preferred_model: str | None = None,
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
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
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self.registry = registry or GeminiModelRegistry()
        self._client = client or genai.Client(api_key=raw_key)

    @property
    def provider_name(self) -> str:
        return f"gemini_{self.credential_source}"

    def discover(self) -> list[str]:
        models = self.registry.discover_models(self._client)
        return [m.model_id for m in models]

    def generate_structured(
        self,
        *,
        operation: str,
        task_input: dict[str, Any],
        required_capabilities: tuple[str, ...],
    ) -> tuple[dict[str, Any], str]:
        if not self.registry.list_models():
            self.registry.discover_models(self._client)

        selected = self.registry.select_model(
            required_capabilities=required_capabilities,
            preferred_model=self._preferred_model,
        )
        prompt = _build_prompt(operation, task_input)

        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                response = self._client.models.generate_content(
                    model=selected.model_id,
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(
                        response_mime_type="application/json",
                    ),
                )
                raw_text = getattr(response, "text", None) or ""
                parsed = json.loads(raw_text)
                if not isinstance(parsed, dict):
                    raise ProviderError(
                        f"Gemini returned non-object JSON for {operation}.",
                        code="BLOL-A005",
                        operation=operation,
                    )
                return parsed, selected.model_id
            except ProviderError:
                raise
            except genai_errors.APIError as exc:
                status_code = getattr(exc, "code", None)
                safe_msg = _redact(str(exc), self._secret_key)
                if status_code in {401, 403}:
                    raise ProviderError(
                        "Gemini authentication failed.",
                        code="BLOL-A004",
                        operation=operation,
                    ) from exc
                if status_code == 429:
                    last_exc = exc
                    if attempt < self._max_retries:
                        time.sleep(0.1 * (attempt + 1))
                        continue
                    raise ProviderError(
                        "Gemini rate limit or quota exceeded.",
                        code="BLOL-A006",
                        operation=operation,
                    ) from exc
                if status_code in {500, 502, 503, 504} and attempt < self._max_retries:
                    last_exc = exc
                    time.sleep(0.1 * (attempt + 1))
                    continue
                raise ProviderError(
                    f"Gemini API error: {safe_msg}",
                    code="BLOL-A001",
                    operation=operation,
                ) from exc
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
