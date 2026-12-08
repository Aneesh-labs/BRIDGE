"""Tests for Stage 4 Unit 4.1.2: Discovery, qualification, fallback, and circuit breaker."""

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
from app.core.config import load_settings
from app.services.learning_orchestrator import LearningOrchestrator


def _make_models():
    return [
        SimpleNamespace(name="models/gemini-2.5-flash", supported_actions=["generateContent"], output_token_limit=65536),
        SimpleNamespace(name="models/gemini-3.5-flash", supported_actions=["generateContent"], output_token_limit=65536),
        SimpleNamespace(name="models/gemini-2.5-flash-image", supported_actions=["generateContent"], output_token_limit=32768),
        SimpleNamespace(name="models/gemma-4-26b-a4b-it", supported_actions=["generateContent"], output_token_limit=32768),
    ]


def test_discovery_filters_image_models_and_deduplicates() -> None:
    models = _make_models() + [_make_models()[0]]
    client = SimpleNamespace(models=SimpleNamespace(list=lambda: models))
    reg = GeminiModelRegistry()
    discovered = reg.discover_models(client)
    ids = [m.model_id for m in discovered]
    assert len(ids) == 4
    img = next(m for m in discovered if m.model_id == "models/gemini-2.5-flash-image")
    assert img.qualification_status == "unsupported"
    cands = reg.get_ranked_candidates(required_capabilities=("reasoning",), family_policy="gemini_only")
    assert [c.model_id for c in cands] == ["models/gemini-2.5-flash", "models/gemini-3.5-flash"]


def test_qualification_probe_caches_and_marks_404_unavailable() -> None:
    models = _make_models()

    def _gen(model, contents, config):
        if model == "models/gemini-2.5-flash":
            raise genai_errors.APIError(404, {"error": {"message": "not found"}})
        return SimpleNamespace(text='{"ok": true}')

    client = SimpleNamespace(models=SimpleNamespace(list=lambda: models, generate_content=_gen))
    reg = GeminiModelRegistry(qualification_ttl_seconds=300)
    reg.discover_models(client)
    qualified = reg.qualify_candidates(client, family_policy="gemini_only", max_probes=3)
    assert [q.model_id for q in qualified] == ["models/gemini-3.5-flash"]
    m25 = next(m for m in reg.list_models() if m.model_id == "models/gemini-2.5-flash")
    assert m25.qualification_status == "unavailable"


def test_fallback_on_404_503_timeout_and_no_fallback_on_401_safety() -> None:
    models = _make_models()
    ok_json = json.dumps(
        {"term": "Entropy", "formal": True, "definition": "Disorder.", "prerequisites": [], "examples": []}
    )

    # 1. Primary 404 -> secondary succeeds
    def _gen_404(model, contents, config):
        if model == "models/gemini-2.5-flash":
            raise genai_errors.APIError(404, {"error": {"message": "not found"}})
        return SimpleNamespace(text=ok_json, candidates=[SimpleNamespace(finish_reason="STOP")])

    prov = GeminiAIProvider(
        api_key="k",
        client=SimpleNamespace(models=SimpleNamespace(list=lambda: models, generate_content=_gen_404)),
    )
    res, mid = prov.generate_structured(operation="DEFINE", task_input={"term": "Entropy"}, required_capabilities=("reasoning",))
    assert mid == "models/gemini-3.5-flash"
    assert prov.last_metadata is not None
    assert prov.last_metadata.fallback_attempted is True
    assert prov.last_metadata.fallback_reason == "404 NOT_FOUND"

    # 2. Primary 503 -> secondary succeeds
    def _gen_503(model, contents, config):
        if model == "models/gemini-2.5-flash":
            raise genai_errors.APIError(503, {"error": {"message": "busy"}})
        return SimpleNamespace(text=ok_json, candidates=[SimpleNamespace(finish_reason="STOP")])

    prov503 = GeminiAIProvider(
        api_key="k",
        max_retries=0,
        client=SimpleNamespace(models=SimpleNamespace(list=lambda: models, generate_content=_gen_503)),
    )
    _, mid503 = prov503.generate_structured(operation="DEFINE", task_input={"term": "Entropy"}, required_capabilities=("reasoning",))
    assert mid503 == "models/gemini-3.5-flash"

    # 3. Primary 401 -> fail fast, NO fallback
    calls = []

    def _gen_401(model, contents, config):
        calls.append(model)
        raise genai_errors.APIError(401, {"error": {"message": "bad key"}})

    prov401 = GeminiAIProvider(
        api_key="k",
        client=SimpleNamespace(models=SimpleNamespace(list=lambda: models, generate_content=_gen_401)),
    )
    with pytest.raises(ProviderError) as exc401:
        prov401.generate_structured(operation="DEFINE", task_input={"term": "Entropy"}, required_capabilities=("reasoning",))
    assert exc401.value.code == "BLOL-A004"
    assert calls == ["models/gemini-2.5-flash"]

    # 4. Primary safety block -> NO fallback
    def _gen_safety(model, contents, config):
        return SimpleNamespace(text="", candidates=[SimpleNamespace(finish_reason="SAFETY")])

    prov_safe = GeminiAIProvider(
        api_key="k",
        client=SimpleNamespace(models=SimpleNamespace(list=lambda: models, generate_content=_gen_safety)),
    )
    with pytest.raises(ProviderError) as exc_safe:
        prov_safe.generate_structured(operation="DEFINE", task_input={"term": "X"}, required_capabilities=("reasoning",))
    assert exc_safe.value.code == "BLOL-A007"


def _get_live_key():
    return os.environ.get("GEMINI_API_KEY") or load_settings().gemini_api_key


@pytest.mark.skipif(_get_live_key() is None, reason="GEMINI_API_KEY not set.")
def test_live_qualification_and_explain_define_quiz_with_fallback() -> None:
    prov = GeminiAIProvider(
        api_key=_get_live_key(),
        family_policy="gemini_only",
        max_retries=1,
        max_fallback_candidates=5,
        max_output_tokens=1024,
    )
    orch = LearningOrchestrator(provider=prov)
    for op_src in [
        'blol "0.1"\nEXPLAIN "Newton\'s Second Law" { depth: introductory }',
        'blol "0.1"\nDEFINE "Entropy" { formal: true }',
        'blol "0.1"\nQUIZ "Thermodynamics" { count: 2, types: [mcq] }',
    ]:
        res = orch.run_blol_with_ulr_context(
            user_id=uuid.uuid4(),
            session_id="live_u412",
            blol_source=op_src,
            query="physics",
            ulr_docs=[],
            permissions=frozenset({"ai:generate", "assessment:create"}),
            capabilities=frozenset({"reasoning", "structured_json"}),
        )
        assert len(res.blol_result.artifacts) == 1
        assert prov.last_metadata is not None
        assert prov.last_metadata.model_family == "gemini"
