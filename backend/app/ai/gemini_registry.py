"""Dynamic Gemini model discovery, model-family classification, and capability registry."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal

from ..bridge_language.errors import ProviderError

CredentialSource = Literal["bridge_managed", "byok"]
ModelFamily = Literal["gemini", "gemma", "other"]
ModelFamilyPolicy = Literal["gemini_only", "any_compatible"]
ModelStatus = Literal[
    "listed",
    "compatible",
    "tested",
    "unavailable",
    "quota_restricted",
    "unsupported",
]


def classify_model_family(model_id: str) -> ModelFamily:
    """Classify model family from its identifier; never label Gemma as Gemini."""
    lower = model_id.lower()
    if "gemini" in lower:
        return "gemini"
    if "gemma" in lower:
        return "gemma"
    return "other"


@dataclass(frozen=True)
class DiscoveredModel:
    model_id: str
    display_name: str
    model_family: ModelFamily
    supported_actions: tuple[str, ...]
    input_token_limit: int | None
    output_token_limit: int | None
    capabilities: frozenset[str]
    status: ModelStatus
    last_checked_at: datetime


def _infer_capabilities(supported_actions: tuple[str, ...]) -> frozenset[str]:
    caps: set[str] = set()
    actions_lower = {a.lower() for a in supported_actions}
    if "generatecontent" in actions_lower or "generate_content" in actions_lower:
        caps.add("reasoning")
        caps.add("structured_json")
    return frozenset(caps)


class GeminiModelRegistry:
    """Discovers and caches available models via the SDK's models.list()."""

    def __init__(self) -> None:
        self._models: dict[str, DiscoveredModel] = {}

    def discover_models(self, client: Any) -> list[DiscoveredModel]:
        """Query `client.models.list()` and record actual returned model metadata."""
        now = datetime.now(timezone.utc)
        discovered: list[DiscoveredModel] = []
        try:
            pager = client.models.list()
            for raw in pager:
                model_id = str(getattr(raw, "name", "") or "")
                if not model_id:
                    continue
                actions = tuple(str(a) for a in (getattr(raw, "supported_actions", None) or ()))
                caps = _infer_capabilities(actions)
                status: ModelStatus = "compatible" if caps else "listed"
                entry = DiscoveredModel(
                    model_id=model_id,
                    display_name=str(getattr(raw, "display_name", None) or model_id),
                    model_family=classify_model_family(model_id),
                    supported_actions=actions,
                    input_token_limit=getattr(raw, "input_token_limit", None),
                    output_token_limit=getattr(raw, "output_token_limit", None),
                    capabilities=caps,
                    status=status,
                    last_checked_at=now,
                )
                self._models[model_id] = entry
                discovered.append(entry)
        except Exception as exc:
            raise ProviderError(
                f"Failed to discover Gemini models ({type(exc).__name__}).",
                code="BLOL-A003",
            ) from exc
        return discovered

    def list_models(self) -> list[DiscoveredModel]:
        return list(self._models.values())

    def select_model(
        self,
        *,
        required_capabilities: tuple[str, ...],
        preferred_model: str | None = None,
        family_policy: ModelFamilyPolicy = "any_compatible",
    ) -> DiscoveredModel:
        req = frozenset(required_capabilities)
        if preferred_model:
            entry = self._models.get(preferred_model)
            if entry is None:
                raise ProviderError(
                    f"Requested model {preferred_model!r} is not in discovered models.",
                    code="BLOL-A003",
                )
            if family_policy == "gemini_only" and entry.model_family != "gemini":
                raise ProviderError(
                    f"Model {preferred_model!r} belongs to family {entry.model_family!r}, violating gemini_only policy.",
                    code="BLOL-A003",
                )
            if not req.issubset(entry.capabilities):
                raise ProviderError(
                    f"Model {preferred_model!r} lacks required capabilities: {sorted(req - entry.capabilities)}.",
                    code="BLOL-A003",
                )
            return entry

        candidates = [
            m
            for m in self._models.values()
            if m.status in {"compatible", "tested"}
            and req.issubset(m.capabilities)
            and (family_policy != "gemini_only" or m.model_family == "gemini")
        ]
        if not candidates:
            raise ProviderError(
                f"No discovered model satisfies capabilities={sorted(req)} under policy={family_policy!r}.",
                code="BLOL-A003",
            )

        # Deterministic selection: prefer gemini family, then higher output_token_limit, then model_id
        family_rank = {"gemini": 0, "gemma": 1, "other": 2}
        candidates.sort(
            key=lambda m: (
                family_rank[m.model_family],
                -(m.output_token_limit or 0),
                m.model_id,
            )
        )
        return candidates[0]
