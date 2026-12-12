"""Tests for Compatibility, Routing Engine, BYOK Fallback, Gateway, and /api/v1/ai/* routes."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, AsyncIterator

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.ai.domain import (
    AIErrorCategory,
    AIHubError,
    AIMessage,
    CapabilitySupport,
    CredentialValidationResult,
    DEFAULT_TASK_REGISTRY,
    FreeStatus,
    ModelCapabilities,
    ModelCataloguePage,
    NormalizedAIRequest,
    NormalizedAIResponse,
    NormalizedModel,
    PricingInfo,
    ProviderCredentials,
    StreamEvent,
    TokenUsage,
)
from app.ai.gateway import AIGatewayService
from app.ai.providers import AdapterRegistry
from app.ai.routing import (
    ModelPreferenceSpec,
    RoutingEngine,
    RoutingPolicySpec,
    check_model_compatibility,
    select_byok_fallback,
)
from app.core.config import Settings
from app.core.security import create_access_token
from app.db.session import get_db_session
from app.main import create_app


def _sample_models() -> list[NormalizedModel]:
    return [
        NormalizedModel(
            provider="openrouter",
            model_id="meta-llama/llama-3.3-70b-instruct:free",
            display_name="Llama 3.3 70B Free",
            model_organization="meta-llama",
            context_window=131072,
            input_modalities=["text"],
            output_modalities=["text"],
            capabilities=ModelCapabilities(
                vision=CapabilitySupport.UNSUPPORTED,
                structured_output=CapabilitySupport.SUPPORTED,
                streaming=CapabilitySupport.SUPPORTED,
            ),
            pricing=PricingInfo(input_per_million=0.0, output_per_million=0.0),
            free_status=FreeStatus.VERIFIED_ZERO_TOKEN_PRICING,
        ),
        NormalizedModel(
            provider="anthropic",
            model_id="claude-sonnet-4-20250514",
            display_name="Claude Sonnet 4",
            model_organization="anthropic",
            context_window=200000,
            input_modalities=["text", "image"],
            output_modalities=["text"],
            capabilities=ModelCapabilities(
                vision=CapabilitySupport.SUPPORTED,
                structured_output=CapabilitySupport.SUPPORTED,
                streaming=CapabilitySupport.SUPPORTED,
            ),
            pricing=PricingInfo(input_per_million=3.0, output_per_million=15.0),
            free_status=FreeStatus.PAID,
        ),
        NormalizedModel(
            provider="gemini",
            model_id="gemini-4-hydrogen",
            display_name="Gemini 4 Hydrogen",
            model_organization="google",
            context_window=1000000,
            input_modalities=["text", "image", "audio", "video"],
            output_modalities=["text"],
            capabilities=ModelCapabilities(
                vision=CapabilitySupport.SUPPORTED,
                structured_output=CapabilitySupport.SUPPORTED,
                streaming=CapabilitySupport.SUPPORTED,
            ),
            pricing=PricingInfo(input_per_million=0.1, output_per_million=0.4),
            free_status=FreeStatus.PAID,
        ),
    ]


def test_compatibility_gates_vision_context_and_free_only() -> None:
    models = _sample_models()
    llama_free, claude, _ = models
    image_task = DEFAULT_TASK_REGISTRY.get("image_learning")
    assert image_task is not None

    # Llama lacks vision -> incompatible for image_learning
    res_img = check_model_compatibility(llama_free, image_task, connected_providers={"openrouter"})
    assert res_img.compatible is False
    assert any("image" in r or "vision" in r for r in res_img.reasons)

    # Claude supports vision -> compatible unless free_only=True
    res_claude = check_model_compatibility(claude, image_task, connected_providers={"anthropic"})
    assert res_claude.compatible is True

    res_free_only = check_model_compatibility(
        claude, image_task, connected_providers={"anthropic"}, free_only=True
    )
    assert res_free_only.compatible is False

    # Context overflow check
    res_ctx = check_model_compatibility(
        llama_free,
        DEFAULT_TASK_REGISTRY.get("general_explanation"),  # type: ignore[arg-type]
        estimated_input_tokens=200000,
        connected_providers={"openrouter"},
    )
    assert res_ctx.compatible is False


def test_routing_precedence_and_byok_only_fallback() -> None:
    router = RoutingEngine()
    models = _sample_models()
    explain_task = DEFAULT_TASK_REGISTRY.get("general_explanation")
    assert explain_task is not None

    # No connected providers -> optional BRIDGE-managed mode
    dec_none = router.select_model(
        task=explain_task,
        catalogue_models=models,
        connected_providers=set(),
        policy=RoutingPolicySpec(),
    )
    assert dec_none.requires_bridge_managed is True

    # Task override wins over default
    dec_override = router.select_model(
        task=explain_task,
        catalogue_models=models,
        connected_providers={"openrouter", "anthropic"},
        policy=RoutingPolicySpec(),
        default_pref=ModelPreferenceSpec(provider_id="openrouter", model_id="meta-llama/llama-3.3-70b-instruct:free", selection_mode="specific"),
        task_pref=ModelPreferenceSpec(provider_id="anthropic", model_id="claude-sonnet-4-20250514", selection_mode="specific"),
    )
    assert dec_override.selected_provider == "anthropic"
    assert dec_override.selected_model_id == "claude-sonnet-4-20250514"

    # Fallback disabled -> None
    assert (
        select_byok_fallback(
            failed_provider="openrouter",
            failed_model_id="meta-llama/llama-3.3-70b-instruct:free",
            task=explain_task,
            catalogue_models=models,
            connected_providers={"openrouter", "gemini"},
            policy=RoutingPolicySpec(fallback_policy="none"),
        )
        is None
    )

    # Fallback enabled -> picks connected gemini alternative
    alt = select_byok_fallback(
        failed_provider="openrouter",
        failed_model_id="meta-llama/llama-3.3-70b-instruct:free",
        task=explain_task,
        catalogue_models=models,
        connected_providers={"openrouter", "gemini"},
        policy=RoutingPolicySpec(fallback_policy="byok_only"),
    )
    assert alt is not None
    assert alt.provider == "gemini"


class _FakeAdapter:
    def __init__(self, provider_id: str, *, fail_generate: bool = False) -> None:
        self.provider_id = provider_id  # type: ignore[assignment]
        self.fail_generate = fail_generate

    async def validate_credentials(self, credentials: ProviderCredentials) -> CredentialValidationResult:
        if "bad" in credentials.api_key.get_secret_value():
            return CredentialValidationResult(
                valid=False, provider=self.provider_id, status="invalid_credentials", message="Invalid key."  # type: ignore[arg-type]
            )
        return CredentialValidationResult(
            valid=True, provider=self.provider_id, status="connected", message="OK"  # type: ignore[arg-type]
        )

    async def list_models(self, credentials: ProviderCredentials | None = None, *, cursor: str | None = None) -> ModelCataloguePage:
        models = [m for m in _sample_models() if m.provider == self.provider_id]
        return ModelCataloguePage(provider=self.provider_id, models=models)  # type: ignore[arg-type]

    async def get_model(self, model_id: str, credentials: ProviderCredentials | None = None) -> NormalizedModel | None:
        return next((m for m in _sample_models() if m.provider == self.provider_id and m.model_id == model_id), None)

    async def generate(self, request: NormalizedAIRequest, credentials: ProviderCredentials, *, model_id: str) -> NormalizedAIResponse:
        if self.fail_generate:
            raise AIHubError("Rate limited", category=AIErrorCategory.RATE_LIMIT, provider=self.provider_id, model_id=model_id)
        return NormalizedAIResponse(
            request_id=request.request_id,
            task_id=request.task_id,
            provider=self.provider_id,  # type: ignore[arg-type]
            model_id=model_id,
            content="OK",
            usage=TokenUsage(input_tokens=10, output_tokens=2, total_tokens=12),
            duration_ms=15.0,
        )

    async def stream(self, request: NormalizedAIRequest, credentials: ProviderCredentials, *, model_id: str) -> AsyncIterator[StreamEvent]:
        yield StreamEvent(type="completed", request_id=request.request_id)


def test_ai_hub_api_end_to_end_connections_models_routing_and_usage(monkeypatch: Any) -> None:
    u1, u2 = uuid.uuid4(), uuid.uuid4()
    conns: dict[uuid.UUID, Any] = {}
    prefs: dict[tuple[uuid.UUID, str, str], Any] = {}
    routing_prefs: dict[uuid.UUID, Any] = {}
    usage_events: list[Any] = []
    audit_events: list[Any] = []

    class _FakeRepo:
        def __init__(self, _session: Any) -> None:
            pass

        async def list_connections(self, user_id: uuid.UUID) -> list[Any]:
            return [c for c in conns.values() if c.user_id == user_id]

        async def get_connection(self, user_id: uuid.UUID, connection_id: uuid.UUID) -> Any:
            c = conns.get(connection_id)
            return c if c and c.user_id == user_id else None

        async def get_connection_by_provider(self, user_id: uuid.UUID, provider_id: str) -> Any:
            return next((c for c in conns.values() if c.user_id == user_id and c.provider_id == provider_id), None)

        async def upsert_connection_with_credential(self, *, connection_id: uuid.UUID, user_id: uuid.UUID, provider_id: str, display_name: str, status: str, blob: Any) -> Any:
            now = datetime.now(timezone.utc)
            cred = SimpleNamespace(
                ciphertext=blob.ciphertext_b64,
                nonce=blob.nonce_b64,
                wrapped_dek=blob.wrapped_dek_b64,
                algorithm=blob.algorithm,
                key_version=blob.key_version,
                key_id=blob.key_id,
            )
            conn = SimpleNamespace(
                id=connection_id,
                user_id=user_id,
                provider_id=provider_id,
                display_name=display_name,
                status=status,
                last_validated_at=now,
                last_used_at=None,
                created_at=now,
                credential=cred,
            )
            conns[connection_id] = conn
            return conn

        async def delete_connection(self, user_id: uuid.UUID, connection_id: uuid.UUID) -> str | None:
            c = conns.get(connection_id)
            if not c or c.user_id != user_id:
                return None
            del conns[connection_id]
            return c.provider_id

        async def list_model_preferences(self, user_id: uuid.UUID) -> list[Any]:
            return [p for (uid, _, _), p in prefs.items() if uid == user_id]

        async def upsert_model_preference(self, *, user_id: uuid.UUID, scope: str, task_id: str, provider_id: str | None, model_id: str | None, selection_mode: str) -> Any:
            p = SimpleNamespace(scope=scope, task_id=task_id, provider_id=provider_id, model_id=model_id, selection_mode=selection_mode)
            prefs[(user_id, scope, task_id)] = p
            return p

        async def delete_task_preference(self, user_id: uuid.UUID, task_id: str) -> None:
            prefs.pop((user_id, "task", task_id), None)

        async def get_or_create_routing_preference(self, user_id: uuid.UUID) -> Any:
            if user_id not in routing_prefs:
                routing_prefs[user_id] = SimpleNamespace(
                    routing_mode="default",
                    fallback_policy="none",
                    provider_priority=["gemini", "anthropic", "openrouter"],
                    prefer_free=True,
                    allow_paid=True,
                    unknown_price_policy="allow",
                    max_estimated_cost_usd=None,
                    automatic_selection_enabled=False,
                )
            return routing_prefs[user_id]

        async def record_usage_event(self, **kw: Any) -> Any:
            ev = SimpleNamespace(id=uuid.uuid4(), created_at=datetime.now(timezone.utc), **kw)
            usage_events.append(ev)
            return ev

        async def list_usage_events(self, user_id: uuid.UUID, **kw: Any) -> list[Any]:
            return [e for e in usage_events if e.user_id == user_id]

        async def record_audit_event(self, **kw: Any) -> Any:
            ev = SimpleNamespace(id=uuid.uuid4(), **kw)
            audit_events.append(ev)
            return ev

    monkeypatch.setattr("app.api.routes.ai_hub.AIHubRepository", _FakeRepo)
    monkeypatch.setattr("app.ai.gateway.service.AIHubRepository", _FakeRepo)

    class _FakeSession:
        async def commit(self) -> None:
            pass

    settings = Settings(
        environment="testing",
        byok_enabled=True,
        ai_encryption_master_key=SecretStr("unit-test-master-key-32-bytes-ok"),
        jwt_secret_key=SecretStr("test-jwt-secret-key-for-ai-hub"),
    )
    app = create_app(settings)

    reg = AdapterRegistry()
    reg.register(_FakeAdapter("openrouter"))
    reg.register(_FakeAdapter("gemini"))
    reg.register(_FakeAdapter("anthropic"))
    gw = AIGatewayService(settings=settings, adapters=reg)
    app.state.ai_gateway = gw

    async def _override_db() -> AsyncIterator[Any]:
        yield _FakeSession()

    app.dependency_overrides[get_db_session] = _override_db

    t1 = create_access_token(user_id=u1, email="s1@example.com", secret_key=settings.jwt_secret_key.get_secret_value())
    t2 = create_access_token(user_id=u2, email="s2@example.com", secret_key=settings.jwt_secret_key.get_secret_value())
    h1 = {"Authorization": f"Bearer {t1}"}
    h2 = {"Authorization": f"Bearer {t2}"}

    with TestClient(app) as client:
        # Hub status
        st = client.get("/api/v1/ai/hub-status", headers=h1)
        assert st.status_code == 200
        assert st.json()["byok_enabled"] is True
        assert st.json()["encryption_configured"] is True

        # Reject invalid key
        bad = client.post(
            "/api/v1/ai/connections",
            json={"provider_id": "openrouter", "api_key": "bad-key-123"},
            headers=h1,
        )
        assert bad.status_code == 400

        # Connect valid OpenRouter key (never returned in response)
        ok = client.post(
            "/api/v1/ai/connections",
            json={"provider_id": "openrouter", "api_key": "sk-or-valid-secret-999"},
            headers=h1,
        )
        assert ok.status_code == 201
        conn_id = ok.json()["id"]
        assert "sk-or-valid-secret-999" not in ok.text

        # Cross-user access must fail
        cross = client.delete(f"/api/v1/ai/connections/{conn_id}", headers=h2)
        assert cross.status_code == 404

        # List models & filter free
        mods = client.get("/api/v1/ai/models?free_only=true", headers=h1)
        assert mods.status_code == 200
        assert mods.json()["total"] == 1
        assert mods.json()["items"][0]["model_id"] == "meta-llama/llama-3.3-70b-instruct:free"

        # Set default model & preview routing
        dp = client.put(
            "/api/v1/ai/preferences/default",
            json={
                "provider_id": "openrouter",
                "model_id": "meta-llama/llama-3.3-70b-instruct:free",
                "selection_mode": "specific",
            },
            headers=h1,
        )
        assert dp.status_code == 200

        prev = client.post(
            "/api/v1/ai/routing/preview",
            json={"task_id": "general_explanation"},
            headers=h1,
        )
        assert prev.status_code == 200
        assert prev.json()["selected_model_id"] == "meta-llama/llama-3.3-70b-instruct:free"

        # Test model & verify usage event recorded
        tm = client.post(
            "/api/v1/ai/models/test",
            json={"provider": "openrouter", "model_id": "meta-llama/llama-3.3-70b-instruct:free"},
            headers=h1,
        )
        assert tm.status_code == 200
        assert tm.json()["generation_succeeded"] is True

        usg = client.get("/api/v1/ai/usage/summary", headers=h1)
        assert usg.status_code == 200
        assert usg.json()["total_requests"] == 1
        assert usg.json()["total_input_tokens"] == 10

        # Disconnect
        dl = client.delete(f"/api/v1/ai/connections/{conn_id}", headers=h1)
        assert dl.status_code == 204
