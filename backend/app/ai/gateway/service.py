"""Unified AI Gateway with circuit breaker, bounded retry, BYOK fallback, and usage tracking."""

from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...bridge_language.errors import ProviderError
from ...bridge_language.providers import AIProvider
from ...core.config import Settings
from ...repositories.ai_hub import AIHubRepository
from ..catalogue.service import ModelCatalogueService
from ..credentials.encryption import EncryptedCredentialBlob, EnvelopeEncryptionService
from ..domain import (
    AIErrorCategory,
    AIHubError,
    AIMessage,
    DEFAULT_TASK_REGISTRY,
    FallbackInfo,
    NormalizedAIRequest,
    NormalizedAIResponse,
    NormalizedModel,
    ProviderCredentials,
    ProviderId,
    TaskDefinition,
)
from ..prompts.templates import get_prompt_template
from ..providers import AdapterRegistry, build_default_adapter_registry
from ..routing import (
    ModelPreferenceSpec,
    RoutingEngine,
    RoutingPolicySpec,
    estimate_tokens_from_text,
    select_byok_fallback,
)


@dataclass
class _CircuitState:
    consecutive_failures: int = 0
    open_until_monotonic: float = 0.0


class ProviderHealthTracker:
    """Lightweight per-provider circuit breaker."""

    def __init__(self, *, threshold: int = 3, cooldown_seconds: float = 60.0) -> None:
        self._threshold = threshold
        self._cooldown = cooldown_seconds
        self._states: dict[str, _CircuitState] = {}

    def is_unhealthy(self, provider: str) -> bool:
        st = self._states.get(provider)
        if st is None:
            return False
        if st.open_until_monotonic > time.monotonic():
            return True
        if st.open_until_monotonic > 0.0:
            st.consecutive_failures = 0
            st.open_until_monotonic = 0.0
        return False

    def unhealthy_set(self) -> set[str]:
        return {p for p in ("gemini", "anthropic", "openrouter") if self.is_unhealthy(p)}

    def record_success(self, provider: str) -> None:
        self._states[provider] = _CircuitState()

    def record_failure(self, provider: str) -> None:
        st = self._states.setdefault(provider, _CircuitState())
        st.consecutive_failures += 1
        if st.consecutive_failures >= self._threshold:
            st.open_until_monotonic = time.monotonic() + self._cooldown


def _compute_cost_info(
    response: NormalizedAIResponse,
    model: NormalizedModel | None,
) -> tuple[float | None, str]:
    if response.usage.provider_reported_cost_usd is not None:
        return float(response.usage.provider_reported_cost_usd), "provider_reported"
    if (
        model is not None
        and model.pricing.input_per_million is not None
        and model.pricing.output_per_million is not None
        and response.usage.input_tokens is not None
        and response.usage.output_tokens is not None
    ):
        est = (
            (response.usage.input_tokens / 1_000_000.0) * model.pricing.input_per_million
            + (response.usage.output_tokens / 1_000_000.0) * model.pricing.output_per_million
        )
        return round(est, 8), "estimated_catalogue"
    return None, "unknown"


class AIGatewayService:
    """Executes normalized AI requests via user BYOK connections or BRIDGE-managed AI."""

    def __init__(
        self,
        *,
        settings: Settings,
        adapters: AdapterRegistry | None = None,
        catalogue: ModelCatalogueService | None = None,
        encryption: EnvelopeEncryptionService | None = None,
        health: ProviderHealthTracker | None = None,
    ) -> None:
        self.settings = settings
        self.adapters = adapters or build_default_adapter_registry(
            timeout_seconds=settings.ai_request_timeout_seconds
        )
        self.catalogue = catalogue or ModelCatalogueService(
            self.adapters, cache_ttl_seconds=settings.ai_catalogue_cache_ttl_seconds
        )
        master = (
            settings.ai_encryption_master_key.get_secret_value()
            if settings.ai_encryption_master_key
            else None
        )
        prev = {
            ver: sec.get_secret_value()
            for ver, sec in settings.ai_encryption_previous_keys.items()
        }
        self.encryption = encryption or EnvelopeEncryptionService(
            master_key=master,
            key_version=settings.ai_encryption_key_version,
            previous_keys=prev,
        )
        self.health = health or ProviderHealthTracker()
        self.router = RoutingEngine()
        self._semaphore = asyncio.Semaphore(settings.ai_max_concurrent_requests)

    async def execute_for_user(
        self,
        *,
        session: AsyncSession,
        user_id: uuid.UUID,
        request: NormalizedAIRequest,
        bridge_managed_fallback: Any | None = None,
    ) -> NormalizedAIResponse:
        repo = AIHubRepository(session)
        task: TaskDefinition = DEFAULT_TASK_REGISTRY.get(request.task_id) or TaskDefinition(
            task_id=request.task_id,
            display_name=request.task_id,
            description="Learning operation",
        )
        connections = await repo.list_connections(user_id)
        connected_conns = {c.provider_id: c for c in connections if c.status == "connected"}
        connected_providers = set(connected_conns.keys())

        prefs = await repo.list_model_preferences(user_id)
        default_pref: ModelPreferenceSpec | None = None
        task_pref: ModelPreferenceSpec | None = None
        for p in prefs:
            if p.scope == "default":
                default_pref = ModelPreferenceSpec(
                    provider_id=p.provider_id,  # type: ignore[arg-type]
                    model_id=p.model_id,
                    selection_mode=p.selection_mode,
                )
            elif p.scope == "task" and p.task_id == request.task_id:
                task_pref = ModelPreferenceSpec(
                    provider_id=p.provider_id,  # type: ignore[arg-type]
                    model_id=p.model_id,
                    selection_mode=p.selection_mode,
                )

        rp = await repo.get_or_create_routing_preference(user_id)
        policy = RoutingPolicySpec(
            routing_mode=rp.routing_mode,
            fallback_policy=rp.fallback_policy,
            provider_priority=tuple(rp.provider_priority or ["gemini", "anthropic", "openrouter"]),  # type: ignore[arg-type]
            prefer_free=rp.prefer_free,
            allow_paid=rp.allow_paid,
            unknown_price_policy=rp.unknown_price_policy,
            max_estimated_cost_usd=rp.max_estimated_cost_usd,
            automatic_selection_enabled=rp.automatic_selection_enabled,
        )

        est_tokens = estimate_tokens_from_text(
            (request.system_instruction or "") + "\n" + "\n".join(m.content for m in request.messages)
        )
        catalogue_models, _ = self.catalogue.query_models(page=1, page_size=200)
        decision = self.router.select_model(
            task=task,
            catalogue_models=catalogue_models,
            connected_providers=connected_providers,
            policy=policy,
            default_pref=default_pref,
            task_pref=task_pref,
            explicit_provider=request.preferred_provider,
            explicit_model_id=request.preferred_model_id,
            estimated_input_tokens=est_tokens,
            unhealthy_providers=self.health.unhealthy_set(),
        )

        if decision.requires_bridge_managed or (
            (not decision.selected_provider or not decision.selected_model_id)
            and policy.fallback_policy != "strict_byok"
            and bridge_managed_fallback is not None
        ):
            if bridge_managed_fallback is not None:
                return await bridge_managed_fallback(request)
            raise AIHubError(
                "No BYOK provider is connected and no BRIDGE-managed provider is available.",
                category=AIErrorCategory.INVALID_API_KEY,
                status_code=503,
            )

        if not decision.selected_provider or not decision.selected_model_id:
            raise AIHubError(
                decision.reason,
                category=AIErrorCategory.CAPABILITY_UNSUPPORTED,
                status_code=422,
            )

        req_id = request.request_id or str(uuid.uuid4())
        request = request.model_copy(update={"request_id": req_id, "user_id": str(user_id)})

        return await self._dispatch_with_retry_and_fallback(
            repo=repo,
            user_id=user_id,
            task=task,
            request=request,
            provider_id=decision.selected_provider,
            model_id=decision.selected_model_id,
            connected_providers=connected_providers,
            catalogue_models=catalogue_models,
            policy=policy,
            estimated_input_tokens=est_tokens,
            allow_fallback=(request.preferred_model_id is None),
        )

    async def _decrypt_credentials(
        self,
        repo: AIHubRepository,
        user_id: uuid.UUID,
        provider_id: ProviderId,
    ) -> ProviderCredentials:
        conn = await repo.get_connection_by_provider(user_id, provider_id)
        if conn is None or conn.credential is None or conn.status != "connected":
            raise AIHubError(
                f"Provider '{provider_id}' is not connected.",
                category=AIErrorCategory.INVALID_API_KEY,
                provider=provider_id,
                status_code=401,
            )
        blob = EncryptedCredentialBlob(
            ciphertext_b64=conn.credential.ciphertext,
            nonce_b64=conn.credential.nonce,
            wrapped_dek_b64=conn.credential.wrapped_dek,
            algorithm=conn.credential.algorithm,
            key_version=conn.credential.key_version,
            key_id=conn.credential.key_id,
        )
        plaintext = self.encryption.decrypt(
            blob,
            user_id=str(user_id),
            connection_id=str(conn.id),
            provider=provider_id,
        )
        from pydantic import SecretStr

        return ProviderCredentials(
            provider=provider_id,
            api_key=SecretStr(plaintext),
            connection_id=str(conn.id),
        )

    async def _dispatch_with_retry_and_fallback(
        self,
        *,
        repo: AIHubRepository,
        user_id: uuid.UUID,
        task: TaskDefinition,
        request: NormalizedAIRequest,
        provider_id: ProviderId,
        model_id: str,
        connected_providers: set[str],
        catalogue_models: list[NormalizedModel],
        policy: RoutingPolicySpec,
        estimated_input_tokens: int,
        allow_fallback: bool,
    ) -> NormalizedAIResponse:
        adapter = self.adapters.get(provider_id)
        if adapter is None:
            raise AIHubError(
                f"No adapter registered for '{provider_id}'.",
                category=AIErrorCategory.UNKNOWN,
                provider=provider_id,
            )

        creds = await self._decrypt_credentials(repo, user_id, provider_id)
        retries = 0
        last_err: AIHubError | None = None

        async with self._semaphore:
            for attempt in range(2):
                try:
                    resp = await adapter.generate(request, creds, model_id=model_id)
                    self.health.record_success(provider_id)
                    cat_model = self.catalogue.get_model(provider_id, model_id)
                    est_cost, cost_src = _compute_cost_info(resp, cat_model)
                    await repo.record_usage_event(
                        user_id=user_id,
                        request_id=request.request_id,
                        task_id=request.task_id,
                        provider_id=provider_id,
                        model_id=model_id,
                        input_tokens=resp.usage.input_tokens,
                        output_tokens=resp.usage.output_tokens,
                        total_tokens=resp.usage.total_tokens,
                        estimated_cost_usd=est_cost,
                        provider_reported_cost_usd=resp.usage.provider_reported_cost_usd,
                        cost_source=cost_src,
                        duration_ms=resp.duration_ms,
                        status="succeeded",
                        retry_count=retries,
                        fallback_used=False,
                    )
                    return resp
                except AIHubError as exc:
                    last_err = exc
                    if not exc.retryable or attempt == 1:
                        break
                    retries += 1
                    await asyncio.sleep(0.3)

        assert last_err is not None
        self.health.record_failure(provider_id)

        # Check explicit BYOK-only fallback permission
        if allow_fallback and policy.fallback_policy == "byok_only":
            alt = select_byok_fallback(
                failed_provider=provider_id,
                failed_model_id=model_id,
                task=task,
                catalogue_models=catalogue_models,
                connected_providers=connected_providers,
                policy=policy,
                estimated_input_tokens=estimated_input_tokens,
                unhealthy_providers=self.health.unhealthy_set(),
            )
            if alt is not None:
                alt_adapter = self.adapters.get(alt.provider)
                if alt_adapter is not None:
                    alt_creds = await self._decrypt_credentials(repo, user_id, alt.provider)
                    async with self._semaphore:
                        resp = await alt_adapter.generate(request, alt_creds, model_id=alt.model_id)
                    self.health.record_success(alt.provider)
                    resp = resp.model_copy(
                        update={
                            "fallback": FallbackInfo(
                                fallback_used=True,
                                original_provider=provider_id,
                                original_model_id=model_id,
                                reason=last_err.message,
                            )
                        }
                    )
                    est_cost, cost_src = _compute_cost_info(resp, alt)
                    await repo.record_usage_event(
                        user_id=user_id,
                        request_id=request.request_id,
                        task_id=request.task_id,
                        provider_id=alt.provider,
                        model_id=alt.model_id,
                        input_tokens=resp.usage.input_tokens,
                        output_tokens=resp.usage.output_tokens,
                        total_tokens=resp.usage.total_tokens,
                        estimated_cost_usd=est_cost,
                        provider_reported_cost_usd=resp.usage.provider_reported_cost_usd,
                        cost_source=cost_src,
                        duration_ms=resp.duration_ms,
                        status="succeeded",
                        retry_count=retries,
                        fallback_used=True,
                    )
                    return resp

        await repo.record_usage_event(
            user_id=user_id,
            request_id=request.request_id,
            task_id=request.task_id,
            provider_id=provider_id,
            model_id=model_id,
            input_tokens=None,
            output_tokens=None,
            total_tokens=None,
            estimated_cost_usd=None,
            provider_reported_cost_usd=None,
            cost_source="unknown",
            duration_ms=0.0,
            status="failed",
            retry_count=retries,
            fallback_used=False,
        )
        raise last_err


_OPERATION_TO_TASK_ID: dict[str, str] = {
    "EXPLAIN": "general_explanation",
    "DEFINE": "general_explanation",
    "QUIZ": "quiz_generation",
    "CURATE_QUIZ_BATCH": "quiz_generation",
    "CURATE_SUMMARY": "notes_reconstruction",
    "CURATE_KNOWLEDGE": "notes_reconstruction",
    "ANALYZE_NOTES": "notes_reconstruction",
    "ANALYZE_SECTION": "section_analysis",
    "GENERATE_QUIZ": "quiz_generation",
    "REVISION_PLAN": "revision_planning",
    "MATHEMATICAL_REASONING": "mathematical_reasoning",
    "IMAGE_LEARNING": "image_learning",
}


class GatewayAIProviderAdapter(AIProvider):
    """Adapts AIGatewayService to BRIDGE's AIProvider interface for learning services."""

    def __init__(
        self,
        *,
        gateway: AIGatewayService,
        session: AsyncSession,
        user_id: uuid.UUID,
        fallback_provider: AIProvider | None = None,
    ) -> None:
        self._gateway = gateway
        self._session = session
        self._user_id = user_id
        self._fallback_provider = fallback_provider
        self.last_metadata: Any = None

    @property
    def provider_name(self) -> str:
        return "ai_gateway"

    async def agenerate_structured(
        self,
        *,
        operation: str,
        task_input: dict[str, Any],
        required_capabilities: tuple[str, ...],
    ) -> tuple[dict[str, Any], str]:
        task_id = _OPERATION_TO_TASK_ID.get(operation, "general_explanation")
        template = get_prompt_template(operation)
        system_prompt = template.system_instruction if template else "Respond with valid JSON only."
        user_prompt = template.render(task_input) if template else str(task_input)

        req = NormalizedAIRequest(
            task_id=task_id,
            request_id=str(uuid.uuid4()),
            system_instruction=system_prompt,
            messages=[AIMessage(role="user", content=user_prompt)],
            response_format="json",
            max_output_tokens=8192 if "CURATE_" in operation else 4096,
        )

        async def _bridge_managed(_req: NormalizedAIRequest) -> NormalizedAIResponse:
            if self._fallback_provider is None:
                raise ProviderError("No BRIDGE-managed AI provider is configured.")
            if hasattr(self._fallback_provider, "agenerate_structured"):
                payload, model_id = await self._fallback_provider.agenerate_structured(  # type: ignore[attr-defined]
                    operation=operation,
                    task_input=task_input,
                    required_capabilities=required_capabilities,
                )
            else:
                payload, model_id = await asyncio.to_thread(
                    self._fallback_provider.generate_structured,
                    operation=operation,
                    task_input=task_input,
                    required_capabilities=required_capabilities,
                )
            return NormalizedAIResponse(
                request_id=_req.request_id,
                task_id=task_id,
                provider="gemini",
                model_id=model_id,
                structured_output=payload,
            )

        try:
            resp = await self._gateway.execute_for_user(
                session=self._session,
                user_id=self._user_id,
                request=req,
                bridge_managed_fallback=_bridge_managed,
            )
            self.last_metadata = type(
                "GatewayMeta",
                (),
                {
                    "duration_ms": resp.duration_ms,
                    "input_tokens": resp.usage.input_tokens,
                    "output_tokens": resp.usage.output_tokens,
                    "attempts": 1,
                    "fallback_attempted": resp.fallback.fallback_used,
                    "provider": resp.provider,
                },
            )()
            if isinstance(resp.structured_output, dict):
                return resp.structured_output, f"{resp.provider}:{resp.model_id}"
            raise ProviderError("AI Gateway did not return a JSON object.")
        except AIHubError as exc:
            raise ProviderError(exc.message) from exc

    def generate_structured(
        self,
        *,
        operation: str,
        task_input: dict[str, Any],
        required_capabilities: tuple[str, ...],
    ) -> tuple[dict[str, Any], str]:
        if self._fallback_provider is not None:
            return self._fallback_provider.generate_structured(
                operation=operation,
                task_input=task_input,
                required_capabilities=required_capabilities,
            )
        raise ProviderError("Synchronous generate_structured requires async agenerate_structured.")
