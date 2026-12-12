"""Tests for PerformanceTrace instrumentation and shared GeminiModelRegistry caching."""

from __future__ import annotations

from types import SimpleNamespace

from app.ai.gemini_provider import GeminiAIProvider
from app.ai.gemini_registry import get_shared_gemini_registry
from app.core.perf import PerformanceTrace


def test_performance_trace_records_stages_and_llm_calls() -> None:
    trace = PerformanceTrace(operation="analyze_notes", request_id="req-abc123")
    with trace.measure("extraction"):
        pass
    with trace.measure("retrieval"):
        pass
    trace.record_llm_call(
        duration_ms=142.5,
        model_id="models/gemini-4-hydrogen",
        provider="gemini_bridge_managed",
        input_tokens=500,
        output_tokens=250,
    )
    total = trace.finish(output_bytes=1024)
    data = trace.to_dict()

    assert total >= 0.0
    assert data["operation"] == "analyze_notes"
    assert data["request_id"] == "req-abc123"
    assert data["llm_calls"] == 1
    assert data["input_tokens"] == 500
    assert data["output_tokens"] == 250
    assert data["output_bytes"] == 1024


def test_shared_registry_caches_discovery_and_prioritizes_gemini_4() -> None:
    list_calls = 0

    class _FakeModels:
        def list(self):
            nonlocal list_calls
            list_calls += 1
            return [
                SimpleNamespace(
                    name="models/gemini-2.5-flash",
                    display_name="Gemini 2.5 Flash",
                    supported_actions=["generateContent"],
                    input_token_limit=1000000,
                    output_token_limit=8192,
                ),
                SimpleNamespace(
                    name="models/gemini-4-hydrogen",
                    display_name="Gemini 4 Hydrogen",
                    supported_actions=["generateContent"],
                    input_token_limit=1000000,
                    output_token_limit=8192,
                ),
            ]

        def generate_content(self, *, model: str, contents: str, config):
            return SimpleNamespace(
                text='{"topic": "Motion", "style": "conceptual", "depth": "intermediate", "summary": "Ok", "sections": ["S1"], "included_elements": [], "grounded": true}',
                candidates=[SimpleNamespace(finish_reason="STOP")],
                usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=50),
            )

    fake_client = SimpleNamespace(models=_FakeModels())
    unique_key = "test-shared-key-unit1-cache-check"
    shared_reg = get_shared_gemini_registry(unique_key)

    p1 = GeminiAIProvider(api_key=unique_key, registry=shared_reg, client=fake_client)
    _, model1 = p1.generate_structured(
        operation="EXPLAIN",
        task_input={"topic": "Motion"},
        required_capabilities=("reasoning",),
    )

    p2 = GeminiAIProvider(api_key=unique_key, registry=shared_reg, client=fake_client)
    _, model2 = p2.generate_structured(
        operation="EXPLAIN",
        task_input={"topic": "Force"},
        required_capabilities=("reasoning",),
    )

    assert list_calls == 1
    assert model1 == "models/gemini-4-hydrogen"
    assert model2 == "models/gemini-4-hydrogen"
    assert get_shared_gemini_registry(unique_key).is_fresh()


def test_resolve_ai_provider_accepts_gemini_default_model() -> None:
    from app.core.config import Settings
    from app.services.learning_api_service import resolve_ai_provider

    settings = Settings(
        environment="testing",
        gemini_api_key="test-key-resolve-provider",
        gemini_default_model="models/gemini-4-hydrogen",
    )
    provider = resolve_ai_provider(settings)
    assert isinstance(provider, GeminiAIProvider)
