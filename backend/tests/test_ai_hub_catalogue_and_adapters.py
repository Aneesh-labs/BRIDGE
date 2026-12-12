"""Unit tests for Model Catalogue normalization, caching, and Gemini/Anthropic/OpenRouter adapters."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import httpx
from pydantic import SecretStr

from app.ai.catalogue import ModelCatalogueService, normalize_openrouter_pricing
from app.ai.domain import (
    AIMessage,
    FreeStatus,
    LifecycleStatus,
    NormalizedAIRequest,
    ProviderCredentials,
)
from app.ai.providers import (
    AdapterRegistry,
    AnthropicAdapter,
    GeminiAdapter,
    OpenRouterAdapter,
)


def test_openrouter_pricing_strict_free_classification() -> None:
    p_free, st_free = normalize_openrouter_pricing({"prompt": "0", "completion": "0", "request": "0"})
    assert st_free == FreeStatus.VERIFIED_ZERO_TOKEN_PRICING
    assert p_free.input_per_million == 0.0
    assert p_free.output_per_million == 0.0

    _, st_partial = normalize_openrouter_pricing({"prompt": "0"})
    assert st_partial == FreeStatus.UNKNOWN

    _, st_neg = normalize_openrouter_pricing({"prompt": "-0.001", "completion": "0"})
    assert st_neg == FreeStatus.UNKNOWN

    p_paid, st_paid = normalize_openrouter_pricing({"prompt": "0.0000015", "completion": "0.000006"})
    assert st_paid == FreeStatus.PAID
    assert p_paid.input_per_million == 1.5
    assert p_paid.output_per_million == 6.0


def test_anthropic_adapter_pagination_lifecycle_generate_and_stream() -> None:
    async def _run() -> None:
        call_count = {"models": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            assert request.headers.get("x-api-key") == "sk-ant-test"
            assert request.headers.get("anthropic-version") == "2023-06-01"
            if request.url.path == "/v1/models":
                call_count["models"] += 1
                if request.url.params.get("after_id") == "m1":
                    return httpx.Response(
                        200,
                        json={
                            "data": [
                                {
                                    "id": "claude-3-5-haiku-20241022",
                                    "display_name": "Claude 3.5 Haiku",
                                    "deprecated_at": "2026-01-01",
                                }
                            ],
                            "has_more": False,
                        },
                    )
                return httpx.Response(
                    200,
                    json={
                        "data": [
                            {
                                "id": "claude-sonnet-4-20250514",
                                "display_name": "Claude Sonnet 4",
                                "max_input_tokens": 200000,
                            }
                        ],
                        "has_more": True,
                        "last_id": "m1",
                    },
                )
            if request.url.path == "/v1/messages":
                body = json.loads(request.content)
                if body.get("stream"):
                    sse = (
                        'data: {"type":"content_block_delta","delta":{"text":"Hello "}}\n\n'
                        'data: {"type":"content_block_delta","delta":{"text":"BRIDGE"}}\n\n'
                        "data: [DONE]\n\n"
                    )
                    return httpx.Response(200, content=sse.encode(), headers={"content-type": "text/event-stream"})
                return httpx.Response(
                    200,
                    json={
                        "id": "msg_1",
                        "model": "claude-sonnet-4-20250514",
                        "stop_reason": "end_turn",
                        "content": [{"type": "text", "text": '{"answer": "ok"}'}],
                        "usage": {"input_tokens": 12, "output_tokens": 8},
                    },
                )
            return httpx.Response(404, json={"error": {"type": "not_found_error"}})

        adapter = AnthropicAdapter(transport=httpx.MockTransport(handler))
        creds = ProviderCredentials(provider="anthropic", api_key=SecretStr("sk-ant-test"))

        val = await adapter.validate_credentials(creds)
        assert val.valid is True

        reg = AdapterRegistry()
        reg.register(adapter)
        catalogue = ModelCatalogueService(reg)
        status = await catalogue.refresh_provider("anthropic", creds)
        assert status.model_count == 2
        assert call_count["models"] == 3

        dep = catalogue.get_model("anthropic", "claude-3-5-haiku-20241022")
        assert dep is not None
        assert dep.lifecycle == LifecycleStatus.DEPRECATED

        req = NormalizedAIRequest(
            task_id="general_explanation",
            request_id="req-ant-1",
            response_format="json",
            messages=[AIMessage(role="user", content="Explain inertia")],
        )
        resp = await adapter.generate(req, creds, model_id="claude-sonnet-4-20250514")
        assert resp.structured_output == {"answer": "ok"}
        assert resp.usage.total_tokens == 20

        events = [ev async for ev in adapter.stream(req, creds, model_id="claude-sonnet-4-20250514")]
        assert [e.type for e in events] == ["started", "delta", "delta", "completed"]
        assert "".join(e.content or "" for e in events if e.type == "delta") == "Hello BRIDGE"

    asyncio.run(_run())


def test_openrouter_adapter_preserves_suffixes_and_failed_refresh_keeps_cache() -> None:
    async def _run() -> None:
        fail_flag = {"fail": False}

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/v1/auth/key":
                return httpx.Response(200, json={"data": {"label": "student-key"}})
            if request.url.path == "/api/v1/models":
                if fail_flag["fail"]:
                    return httpx.Response(503, json={"error": {"message": "down"}})
                return httpx.Response(
                    200,
                    json={
                        "data": [
                            {
                                "id": "meta-llama/llama-3.3-70b-instruct:free",
                                "name": "Llama 3.3 70B Instruct",
                                "context_length": 131072,
                                "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]},
                                "supported_parameters": ["response_format", "tools"],
                                "pricing": {"prompt": "0", "completion": "0"},
                            },
                            {
                                "id": "openai/gpt-4o-mini",
                                "name": "GPT-4o mini",
                                "context_length": 128000,
                                "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
                                "supported_parameters": ["response_format", "structured_outputs"],
                                "pricing": {"prompt": "0.00000015", "completion": "0.0000006"},
                            },
                        ]
                    },
                )
            if request.url.path == "/api/v1/chat/completions":
                return httpx.Response(
                    200,
                    json={
                        "id": "or-1",
                        "model": "meta-llama/llama-3.3-70b-instruct:free",
                        "choices": [{"finish_reason": "stop", "message": {"content": '{"concept": "force"}'}}],
                        "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30, "cost": 0.0},
                    },
                )
            return httpx.Response(404)

        adapter = OpenRouterAdapter(transport=httpx.MockTransport(handler))
        creds = ProviderCredentials(provider="openrouter", api_key=SecretStr("sk-or-test"))
        reg = AdapterRegistry()
        reg.register(adapter)
        catalogue = ModelCatalogueService(reg)

        st1 = await catalogue.refresh_provider("openrouter", creds)
        assert st1.model_count == 2
        llama = catalogue.get_model("openrouter", "meta-llama/llama-3.3-70b-instruct:free")
        assert llama is not None
        assert llama.model_organization == "meta-llama"
        assert llama.free_status == FreeStatus.VERIFIED_ZERO_TOKEN_PRICING

        # Sorting by input_price must put free (0.0) before paid (0.15)
        items, total = catalogue.query_models(sort_by="input_price")
        assert total == 2
        assert items[0].model_id == "meta-llama/llama-3.3-70b-instruct:free"

        # Failed refresh must preserve cached models
        fail_flag["fail"] = True
        st2 = await catalogue.refresh_provider("openrouter", creds)
        assert st2.last_error is not None
        assert catalogue.get_model("openrouter", "meta-llama/llama-3.3-70b-instruct:free") is not None

        req = NormalizedAIRequest(
            task_id="general_explanation",
            request_id="req-or-1",
            response_format="json",
            messages=[AIMessage(role="user", content="Explain force")],
        )
        resp = await adapter.generate(req, creds, model_id="meta-llama/llama-3.3-70b-instruct:free")
        assert resp.structured_output == {"concept": "force"}
        assert resp.usage.provider_reported_cost_usd == 0.0

    asyncio.run(_run())


def test_gemini_adapter_mocked_list_and_generate() -> None:
    async def _run() -> None:
        fake_models = [
            SimpleNamespace(
                name="models/gemini-4-hydrogen",
                display_name="Gemini 4 Hydrogen",
                description="Fast balanced model",
                input_token_limit=1000000,
                output_token_limit=65536,
                supported_actions=["generateContent"],
            )
        ]

        class FakeClient:
            def __init__(self) -> None:
                self.models = SimpleNamespace(
                    list=lambda: fake_models,
                    get=lambda model: fake_models[0],
                    generate_content=lambda **kw: SimpleNamespace(
                        text='{"title": "Kinematics"}',
                        usage_metadata=SimpleNamespace(
                            prompt_token_count=15,
                            candidates_token_count=7,
                            total_token_count=22,
                        ),
                    ),
                )

        class TestGeminiAdapter(GeminiAdapter):
            def _build_client(self, api_key: str):
                return FakeClient()

        adapter = TestGeminiAdapter()
        creds = ProviderCredentials(provider="gemini", api_key=SecretStr("AIza-fake"))
        val = await adapter.validate_credentials(creds)
        assert val.valid is True

        page = await adapter.list_models(creds)
        assert len(page.models) == 1
        assert page.models[0].model_id == "gemini-4-hydrogen"

        req = NormalizedAIRequest(
            task_id="general_explanation",
            request_id="req-gem-1",
            response_format="json",
            messages=[AIMessage(role="user", content="Explain kinematics")],
        )
        resp = await adapter.generate(req, creds, model_id="gemini-4-hydrogen")
        assert resp.structured_output == {"title": "Kinematics"}
        assert resp.usage.total_tokens == 22

    asyncio.run(_run())
