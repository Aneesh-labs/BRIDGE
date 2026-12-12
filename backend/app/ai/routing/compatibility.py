"""Capability, context-window, and cost compatibility engine."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..domain.models import (
    AvailabilityStatus,
    CapabilitySupport,
    FreeStatus,
    LifecycleStatus,
    NormalizedModel,
)
from ..domain.tasks import TaskDefinition


@dataclass(frozen=True)
class CompatibilityResult:
    compatible: bool
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    estimated_input_tokens: int = 0


def estimate_tokens_from_text(text: str) -> int:
    """Fast deterministic token approximation (~4 chars/token)."""
    if not text:
        return 0
    return max(1, len(text) // 4)


def check_model_compatibility(
    model: NormalizedModel,
    task: TaskDefinition,
    *,
    estimated_input_tokens: int = 0,
    connected_providers: set[str] | None = None,
    prefer_free: bool = False,
    free_only: bool = False,
    allow_paid: bool = True,
    unknown_price_policy: str = "allow",
    max_estimated_cost_usd: float | None = None,
) -> CompatibilityResult:
    reasons: list[str] = []
    warnings: list[str] = []

    if connected_providers is not None and model.provider not in connected_providers:
        reasons.append(f"Provider '{model.provider}' is not connected.")

    if model.lifecycle == LifecycleStatus.RETIRED or model.availability == AvailabilityStatus.RETIRED:
        reasons.append(f"Model '{model.model_id}' is retired.")
    elif model.lifecycle == LifecycleStatus.DEPRECATED or model.availability == AvailabilityStatus.DEPRECATED:
        warnings.append(f"Model '{model.model_id}' is deprecated.")

    # Input modality checks
    in_mods = {m.lower() for m in model.input_modalities}
    for req_mod in task.required_input_modalities:
        if req_mod.lower() not in in_mods:
            reasons.append(f"Model '{model.model_id}' does not support '{req_mod}' input.")

    # Capability checks
    for cap in task.required_capabilities:
        support = getattr(model.capabilities, cap, CapabilitySupport.UNKNOWN)
        if support == CapabilitySupport.UNSUPPORTED:
            reasons.append(f"Model '{model.model_id}' does not support required capability '{cap}'.")
        elif support == CapabilitySupport.UNKNOWN:
            warnings.append(f"Capability '{cap}' is unverified for '{model.model_id}'.")

    if task.required_output_format == "json_schema":
        if model.capabilities.json_schema == CapabilitySupport.UNSUPPORTED:
            reasons.append(f"Model '{model.model_id}' does not support JSON Schema output.")

    # Context window check
    if model.context_window is not None:
        needed = estimated_input_tokens + task.recommended_max_output_tokens
        if estimated_input_tokens > model.context_window:
            reasons.append(
                f"Estimated input ({estimated_input_tokens} tokens) exceeds context window ({model.context_window})."
            )
        elif needed > model.context_window:
            warnings.append(
                f"Input + recommended output ({needed}) is close to context window ({model.context_window})."
            )
    else:
        warnings.append("Model context window is unknown; token limit cannot be pre-verified.")

    # Cost policy checks
    if free_only and model.free_status != FreeStatus.VERIFIED_ZERO_TOKEN_PRICING:
        reasons.append("Free-only policy is enabled and model does not have verified zero token pricing.")
    if not allow_paid and model.free_status == FreeStatus.PAID:
        reasons.append("Paid BYOK models are disabled in routing preferences.")
    if unknown_price_policy == "reject" and model.free_status == FreeStatus.UNKNOWN:
        reasons.append("Pricing is unknown and unknown-price policy is set to reject.")
    elif model.free_status == FreeStatus.UNKNOWN:
        warnings.append("Model pricing is unknown in the catalogue.")

    if max_estimated_cost_usd is not None and model.pricing.input_per_million is not None and model.pricing.output_per_million is not None:
        est_cost = (
            (estimated_input_tokens / 1_000_000) * model.pricing.input_per_million
            + (task.recommended_max_output_tokens / 1_000_000) * model.pricing.output_per_million
        )
        if est_cost > max_estimated_cost_usd:
            reasons.append(
                f"Estimated cost (${est_cost:.4f}) exceeds configured ceiling (${max_estimated_cost_usd:.4f})."
            )

    return CompatibilityResult(
        compatible=len(reasons) == 0,
        reasons=reasons,
        warnings=warnings,
        estimated_input_tokens=estimated_input_tokens,
    )
