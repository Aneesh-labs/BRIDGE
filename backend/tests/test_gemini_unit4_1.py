"""Tests for Stage 4 Unit 4.1: Gemini config, model discovery, and GeminiAIProvider."""

from __future__ import annotations

import json
import os
import uuid
from types import SimpleNamespace

import pytest
from google.genai import errors as genai_errors

from app.ai.gemini_provider import GeminiAIProvider
from app.ai.gemini_registry import GeminiModelRegistry
from app.bridge_language.errors import ProviderError
from app.bridge_language.models import ExplanationArtifact
from app.core.config import load_settings
from app.services.learning_orchestrator import LearningOrchestrator


def _fake_client(models=None, response_text=None, side_effect=None):
    class _Models:
        def list(self):
            return list(models or [])

        def generate_content(self, **kwargs):
            if side_effect is not None:
                raise side_effect
            return SimpleNamespace(text=response_text)

    return SimpleNamespace(models=_Models())


def test_missing_and_valid_gemini_config(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    s_empty = load_settings(env_file=tmp_path / "none.env")
    assert s_empty.gemini_api_key is None
    with pytest.raises(ProviderError, match="not configured"):
        GeminiAIProvider(api_key=s_empty.gemini_api_key)

    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-key-xyz")
    s_valid = load_settings(env_file=tmp_path / "none.env")
    assert s_valid.gemini_api_key is not None
    assert "test-secret-key-xyz" not in repr(s_valid)


def test_model_discovery_empty_and_unsupported_selection() -> None:
    reg = GeminiModelRegistry()
    assert reg.discover_models(_fake_client(models=[])) == []
    with pytest.raises(ProviderError, match="No discovered model"):
        reg.select_model(required_capabilities=("reasoning",))

    models = [
        SimpleNamespace(
            name="models/gemini-2.5-flash",
            display_name="Gemini 2.5 Flash",
            supported_actions=["generateContent"],
            input_token_limit=1000000,
            output_token_limit=8192,
        ),
        SimpleNamespace(
            name="models/embedding-001",
            display_name="Embedding",
            supported_actions=["embedContent"],
            input_token_limit=2048,
            output_token_limit=None,
        ),
    ]
    discovered = reg.discover_models(_fake_client(models=models))
    assert len(discovered) == 2
    sel = reg.select_model(required_capabilities=("reasoning", "structured_json"))
    assert sel.model_id == "models/gemini-2.5-flash"

    with pytest.raises(ProviderError, match="violating gemini_only policy"):
        reg.select_model(required_capabilities=("reasoning",), preferred_model="models/embedding-001")


def test_provider_errors_rate_limit_timeout_and_secret_redaction() -> None:
    models = [SimpleNamespace(name="models/gemini-2.5-flash", supported_actions=["generateContent"])]
    secret = "AIzaSyFakeSecret12345"

    # Auth error (401)
    p_auth = GeminiAIProvider(
        api_key=secret,
        client=_fake_client(models=models, side_effect=genai_errors.APIError(401, {"error": {"message": f"bad {secret}"}})),
    )
    with pytest.raises(ProviderError, match="authentication failed") as exc_auth:
        p_auth.generate_structured(operation="EXPLAIN", task_input={}, required_capabilities=("reasoning",))
    assert secret not in str(exc_auth.value)

    # Rate limit (429)
    p_rate = GeminiAIProvider(
        api_key=secret,
        max_retries=1,
        client=_fake_client(models=models, side_effect=genai_errors.APIError(429, {"error": {"message": "quota"}})),
    )
    with pytest.raises(ProviderError, match="429 RATE_LIMIT"):
        p_rate.generate_structured(operation="EXPLAIN", task_input={}, required_capabilities=("reasoning",))

    # Timeout
    p_to = GeminiAIProvider(
        api_key=secret,
        max_retries=0,
        client=_fake_client(models=models, side_effect=TimeoutError("timed out")),
    )
    with pytest.raises(ProviderError, match="TimeoutError"):
        p_to.generate_structured(operation="EXPLAIN", task_input={}, required_capabilities=("reasoning",))


def test_mocked_end_to_end_learning_operation_with_gemini_provider() -> None:
    models = [SimpleNamespace(name="models/gemini-2.5-flash", supported_actions=["generateContent"])]
    payload = json.dumps(
        {
            "topic": "Entropy",
            "style": "conceptual",
            "depth": "intermediate",
            "summary": "Mocked Gemini explanation.",
            "sections": ["Overview"],
            "included_elements": [],
            "grounded": False,
        }
    )
    provider = GeminiAIProvider(
        api_key="test-key",
        credential_source="byok",
        client=_fake_client(models=models, response_text=payload),
    )
    orch = LearningOrchestrator(provider=provider)
    res = orch.run_blol_with_ulr_context(
        user_id=uuid.uuid4(),
        session_id="s1",
        blol_source='blol "0.1"\nEXPLAIN "Entropy" { depth: intermediate }',
        query="entropy",
        ulr_docs=[],
        permissions=frozenset({"ai:generate"}),
        capabilities=frozenset({"reasoning"}),
    )
    assert isinstance(res.blol_result.artifacts[0], ExplanationArtifact)
    assert res.blol_result.invocations[0].provider == "gemini_byok"


def _get_live_key():
    if os.environ.get("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"]
    s = load_settings()
    return s.gemini_api_key


@pytest.mark.skipif(
    _get_live_key() is None,
    reason="GEMINI_API_KEY not set in env or .env; skipping live Gemini API integration test.",
)
def test_live_gemini_model_discovery() -> None:
    provider = GeminiAIProvider(api_key=_get_live_key())
    models = provider.discover()
    assert len(models) > 0


@pytest.mark.skipif(
    _get_live_key() is None,
    reason="GEMINI_API_KEY not set in env or .env; skipping live Gemini API integration test.",
)
def test_live_gemini_explain_operation() -> None:
    provider = GeminiAIProvider(api_key=_get_live_key())
    orch = LearningOrchestrator(provider=provider)
    res = orch.run_blol_with_ulr_context(
        user_id=uuid.uuid4(),
        session_id="live_s1",
        blol_source='blol "0.1"\nEXPLAIN "Newton\'s Second Law" { depth: introductory }',
        query="Newton",
        ulr_docs=[],
        permissions=frozenset({"ai:generate"}),
        capabilities=frozenset({"reasoning"}),
    )
    art = res.blol_result.artifacts[0]
    assert isinstance(art, ExplanationArtifact)
    assert len(art.summary) > 0
