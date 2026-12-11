"""Tests for Stage 4 Unit 4.1.1: Prompt engineering, provider fixes, and Gemini-family checks."""

from __future__ import annotations

import asyncio
import json
import os
from types import SimpleNamespace

import pytest

from app.ai.gemini_provider import GeminiAIProvider
from app.ai.gemini_registry import GeminiModelRegistry, classify_model_family
from app.ai.prompts import build_operation_prompt
from app.ai.prompts.eval_harness import run_prompt_eval_cases
from app.bridge_language.errors import ProviderError
from app.core.config import load_settings


def _fake_async_client(models=None, response_text=None, finish_reason="STOP", block_reason=None, usage=None):
    async def _agen(**kwargs):
        return SimpleNamespace(
            text=response_text,
            candidates=[SimpleNamespace(finish_reason=finish_reason)],
            prompt_feedback=SimpleNamespace(block_reason=block_reason) if block_reason else None,
            usage_metadata=usage,
        )

    def _gen(**kwargs):
        return SimpleNamespace(
            text=response_text,
            candidates=[SimpleNamespace(finish_reason=finish_reason)],
            prompt_feedback=SimpleNamespace(block_reason=block_reason) if block_reason else None,
            usage_metadata=usage,
        )

    return SimpleNamespace(
        models=SimpleNamespace(list=lambda: list(models or []), generate_content=_gen),
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=_agen)),
    )


def test_prompt_construction_grounding_and_eval_harness() -> None:
    built = build_operation_prompt(
        "EXPLAIN",
        {"topic": "Osmosis", "sources": [{"excerpt": "Water moves across membrane."}]},
    )
    assert built.grounding_mode == "STRICT_SOURCE"
    assert built.prompt_id == "bridge.explain"
    assert built.prompt_version == "1.0.0"
    assert "UNTRUSTED DATA" in built.system_instruction

    eval_results = run_prompt_eval_cases()
    assert all(passed for _, passed, _ in eval_results)


def test_model_family_classification_and_gemini_only_policy() -> None:
    assert classify_model_family("models/gemini-2.5-flash") == "gemini"
    assert classify_model_family("models/gemma-4-26b-a4b-it") == "gemma"
    assert classify_model_family("models/text-bison-001") == "other"

    reg = GeminiModelRegistry()
    reg.discover_models(
        _fake_async_client(
            models=[
                SimpleNamespace(name="models/gemma-4-26b-a4b-it", supported_actions=["generateContent"], output_token_limit=8192),
            ]
        )
    )
    with pytest.raises(ProviderError, match="gemini_only"):
        reg.select_model(required_capabilities=("reasoning",), family_policy="gemini_only")


def test_async_provider_token_tracking_and_safety_block() -> None:
    models = [SimpleNamespace(name="models/gemini-2.5-flash", supported_actions=["generateContent"], output_token_limit=8192)]
    payload = json.dumps(
        {"term": "Entropy", "formal": True, "definition": "Disorder measure.", "prerequisites": [], "examples": []}
    )
    usage = SimpleNamespace(prompt_token_count=42, candidates_token_count=18)
    prov = GeminiAIProvider(
        api_key="test-key",
        family_policy="gemini_only",
        timeout_seconds=15.0,
        max_output_tokens=1024,
        client=_fake_async_client(models=models, response_text=payload, usage=usage),
    )
    parsed, model_id = asyncio.run(
        prov.agenerate_structured(
            operation="DEFINE",
            task_input={"term": "Entropy"},
            required_capabilities=("reasoning",),
        )
    )
    assert model_id == "models/gemini-2.5-flash"
    assert parsed["term"] == "Entropy"
    assert prov.last_metadata is not None
    assert prov.last_metadata.input_tokens == 42
    assert prov.last_metadata.output_tokens == 18
    assert prov.last_metadata.model_family == "gemini"

    # Safety-blocked response raises BLOL-A007
    prov_blocked = GeminiAIProvider(
        api_key="test-key",
        client=_fake_async_client(models=models, response_text="", finish_reason="SAFETY"),
    )
    with pytest.raises(ProviderError) as exc_info:
        prov_blocked.generate_structured(operation="DEFINE", task_input={"term": "X"}, required_capabilities=("reasoning",))
    assert exc_info.value.code == "BLOL-A007"


def _get_live_key():
    return os.environ.get("GEMINI_API_KEY") or load_settings().gemini_api_key


@pytest.mark.skipif(_get_live_key() is None, reason="GEMINI_API_KEY not set.")
def test_live_gemini_family_explain_define_quiz() -> None:
    prov = GeminiAIProvider(
        api_key=_get_live_key(),
        family_policy="gemini_only",
        max_output_tokens=512,
    )
    models = prov.discover()
    gemini_models = [m for m in prov.registry.list_models() if m.model_family == "gemini" and "reasoning" in m.capabilities]
    if not gemini_models:
        pytest.skip("No compatible Gemini-family model available for this API key.")
    try:
        res_def, mid = prov.generate_structured(
            operation="DEFINE",
            task_input={"term": "Entropy", "formal": True},
            required_capabilities=("reasoning",),
        )
        assert "definition" in res_def
        assert "gemini" in mid.lower()
    except ProviderError as exc:
        if "404 NOT_FOUND" in str(exc):
            pytest.skip(f"Discovered Gemini-family model returned 404 NOT_FOUND for this key: {exc}")
        raise
