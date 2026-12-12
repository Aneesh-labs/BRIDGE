"""Deterministic capability-aware Model Routing Engine."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..domain.models import FreeStatus, NormalizedModel, ProviderId
from ..domain.tasks import TaskDefinition
from .compatibility import CompatibilityResult, check_model_compatibility


@dataclass(frozen=True)
class ModelPreferenceSpec:
    provider_id: ProviderId | None = None
    model_id: str | None = None
    selection_mode: str = "inherit"  # "inherit" | "specific" | "auto"


@dataclass(frozen=True)
class RoutingPolicySpec:
    routing_mode: str = "default"  # "default" | "auto"
    fallback_policy: str = "none"  # "none" | "byok_only"
    provider_priority: tuple[ProviderId, ...] = ("gemini", "anthropic", "openrouter")
    prefer_free: bool = True
    allow_paid: bool = True
    unknown_price_policy: str = "allow"
    max_estimated_cost_usd: float | None = None
    automatic_selection_enabled: bool = False
    free_only: bool = False


@dataclass(frozen=True)
class RoutingDecision:
    selected_provider: ProviderId | None
    selected_model_id: str | None
    mode_used: str
    reason: str
    requires_bridge_managed: bool = False
    warnings: list[str] = field(default_factory=list)
    rejected_reasons: dict[str, list[str]] = field(default_factory=dict)


def _score_candidate(
    model: NormalizedModel,
    *,
    policy: RoutingPolicySpec,
    unhealthy_providers: set[str],
) -> tuple[int, int, int, float, int, str]:
    """Deterministic ranking tuple (smaller is better)."""
    unhealthy_penalty = 1 if model.provider in unhealthy_providers else 0
    try:
        prio_idx = policy.provider_priority.index(model.provider)
    except ValueError:
        prio_idx = 99
    free_rank = (
        0
        if (policy.prefer_free and model.free_status == FreeStatus.VERIFIED_ZERO_TOKEN_PRICING)
        else (1 if model.free_status == FreeStatus.VERIFIED_ZERO_TOKEN_PRICING else 2)
    )
    known_price = (
        (model.pricing.input_per_million or 0.0) + (model.pricing.output_per_million or 0.0)
        if model.pricing.input_per_million is not None and model.pricing.output_per_million is not None
        else 9999.0
    )
    ctx_rank = -(model.context_window or 0)
    return (unhealthy_penalty, prio_idx, free_rank, known_price, ctx_rank, model.model_id)


class RoutingEngine:
    """Selects a provider & model deterministically following strict precedence rules."""

    def select_model(
        self,
        *,
        task: TaskDefinition,
        catalogue_models: list[NormalizedModel],
        connected_providers: set[str],
        policy: RoutingPolicySpec,
        default_pref: ModelPreferenceSpec | None = None,
        task_pref: ModelPreferenceSpec | None = None,
        explicit_provider: ProviderId | None = None,
        explicit_model_id: str | None = None,
        estimated_input_tokens: int = 0,
        unhealthy_providers: set[str] | None = None,
    ) -> RoutingDecision:
        unhealthy = unhealthy_providers or set()
        by_key = {(m.provider, m.model_id): m for m in catalogue_models}
        rejected: dict[str, list[str]] = {}

        def _check(m: NormalizedModel) -> CompatibilityResult:
            return check_model_compatibility(
                m,
                task,
                estimated_input_tokens=estimated_input_tokens,
                connected_providers=connected_providers,
                prefer_free=policy.prefer_free,
                free_only=policy.free_only,
                allow_paid=policy.allow_paid,
                unknown_price_policy=policy.unknown_price_policy,
                max_estimated_cost_usd=policy.max_estimated_cost_usd,
            )

        # 1. Explicit per-request model selection (never silently replaced)
        if explicit_provider and explicit_model_id:
            if explicit_provider not in connected_providers:
                return RoutingDecision(
                    selected_provider=None,
                    selected_model_id=None,
                    mode_used="explicit",
                    reason=f"Explicitly selected provider '{explicit_provider}' is not connected.",
                )
            model = by_key.get((explicit_provider, explicit_model_id))
            if model is None:
                return RoutingDecision(
                    selected_provider=explicit_provider,
                    selected_model_id=explicit_model_id,
                    mode_used="explicit",
                    reason="Using explicitly requested model (not found in local catalogue cache).",
                    warnings=["Model metadata not in local cache; compatibility unverified."],
                )
            compat = _check(model)
            if not compat.compatible:
                return RoutingDecision(
                    selected_provider=None,
                    selected_model_id=None,
                    mode_used="explicit",
                    reason="; ".join(compat.reasons),
                    rejected_reasons={f"{model.provider}:{model.model_id}": compat.reasons},
                )
            return RoutingDecision(
                selected_provider=model.provider,
                selected_model_id=model.model_id,
                mode_used="explicit",
                reason="Matched explicit per-request model selection.",
                warnings=compat.warnings,
            )

        # No BYOK providers connected -> optional BRIDGE-managed AI mode
        if not connected_providers:
            return RoutingDecision(
                selected_provider=None,
                selected_model_id=None,
                mode_used="bridge_managed",
                reason="No BYOK providers connected; using BRIDGE-managed AI.",
                requires_bridge_managed=True,
            )

        # 2. Task-specific model override
        if task_pref and task_pref.selection_mode == "specific" and task_pref.provider_id and task_pref.model_id:
            model = by_key.get((task_pref.provider_id, task_pref.model_id))
            if model is None:
                if task_pref.provider_id in connected_providers:
                    return RoutingDecision(
                        selected_provider=task_pref.provider_id,
                        selected_model_id=task_pref.model_id,
                        mode_used="task_override",
                        reason=f"Using task-specific override for '{task.task_id}'.",
                    )
                return RoutingDecision(
                    selected_provider=None,
                    selected_model_id=None,
                    mode_used="task_override",
                    reason=f"Task override provider '{task_pref.provider_id}' is disconnected.",
                )
            compat = _check(model)
            if compat.compatible:
                return RoutingDecision(
                    selected_provider=model.provider,
                    selected_model_id=model.model_id,
                    mode_used="task_override",
                    reason=f"Matched task-specific override for '{task.task_id}'.",
                    warnings=compat.warnings,
                )
            rejected[f"{model.provider}:{model.model_id}"] = compat.reasons
            if not (policy.automatic_selection_enabled or policy.routing_mode == "auto"):
                return RoutingDecision(
                    selected_provider=None,
                    selected_model_id=None,
                    mode_used="task_override",
                    reason="; ".join(compat.reasons),
                    rejected_reasons=rejected,
                )

        # 3 & 5. Automatic compatible selection (if task chose auto, or default is absent/incompatible and auto is enabled)
        task_wants_auto = task_pref is not None and task_pref.selection_mode == "auto"

        # 4. Compatible default model (unless task explicitly requested auto)
        if not task_wants_auto and default_pref and default_pref.provider_id and default_pref.model_id:
            model = by_key.get((default_pref.provider_id, default_pref.model_id))
            if model is None and default_pref.provider_id in connected_providers:
                return RoutingDecision(
                    selected_provider=default_pref.provider_id,
                    selected_model_id=default_pref.model_id,
                    mode_used="default",
                    reason="Using student's selected default model.",
                )
            if model is not None:
                compat = _check(model)
                if compat.compatible:
                    return RoutingDecision(
                        selected_provider=model.provider,
                        selected_model_id=model.model_id,
                        mode_used="default",
                        reason="Matched student's default model.",
                        warnings=compat.warnings,
                    )
                rejected[f"{model.provider}:{model.model_id}"] = compat.reasons

        # Automatic selection path
        if task_wants_auto or policy.automatic_selection_enabled or policy.routing_mode == "auto":
            eligible: list[tuple[NormalizedModel, CompatibilityResult]] = []
            for m in catalogue_models:
                if m.provider not in connected_providers:
                    continue
                compat = _check(m)
                if compat.compatible:
                    eligible.append((m, compat))
                else:
                    rejected[f"{m.provider}:{m.model_id}"] = compat.reasons

            if eligible:
                eligible.sort(
                    key=lambda pair: _score_candidate(
                        pair[0], policy=policy, unhealthy_providers=unhealthy
                    )
                )
                best_model, best_compat = eligible[0]
                return RoutingDecision(
                    selected_provider=best_model.provider,
                    selected_model_id=best_model.model_id,
                    mode_used="auto",
                    reason=f"Automatically selected compatible model '{best_model.display_name}' ({best_model.provider}).",
                    warnings=best_compat.warnings,
                    rejected_reasons=rejected,
                )

        return RoutingDecision(
            selected_provider=None,
            selected_model_id=None,
            mode_used="none",
            reason="No compatible connected BYOK model is available for this task under current routing/cost policies.",
            rejected_reasons=rejected,
        )
