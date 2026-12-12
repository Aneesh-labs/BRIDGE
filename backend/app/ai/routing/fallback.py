"""BYOK-only fallback selection engine (never silently consumes BRIDGE credits)."""

from __future__ import annotations

from ..domain.models import NormalizedModel, ProviderId
from ..domain.tasks import TaskDefinition
from .compatibility import check_model_compatibility
from .engine import RoutingPolicySpec, _score_candidate


def select_byok_fallback(
    *,
    failed_provider: ProviderId,
    failed_model_id: str,
    task: TaskDefinition,
    catalogue_models: list[NormalizedModel],
    connected_providers: set[str],
    policy: RoutingPolicySpec,
    estimated_input_tokens: int = 0,
    unhealthy_providers: set[str] | None = None,
) -> NormalizedModel | None:
    """Return an eligible connected BYOK alternative only when fallback_policy == 'byok_only'."""
    if policy.fallback_policy != "byok_only":
        return None

    unhealthy = set(unhealthy_providers or set()) | {failed_provider}
    candidates: list[NormalizedModel] = []
    for m in catalogue_models:
        if m.provider not in connected_providers:
            continue
        if m.provider == failed_provider and m.model_id == failed_model_id:
            continue
        compat = check_model_compatibility(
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
        if compat.compatible:
            candidates.append(m)

    if not candidates:
        return None
    candidates.sort(
        key=lambda m: _score_candidate(m, policy=policy, unhealthy_providers=unhealthy)
    )
    return candidates[0]
