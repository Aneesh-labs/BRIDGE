"""Dynamic Gemini model discovery and capability registry."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal

from ..bridge_language.errors import ProviderError

CredentialSource = Literal["bridge_managed", "byok"]
ModelStatus = Literal[
    "listed",
    "compatible",
    "tested",
    "unavailable",
    "quota_restricted",
    "unsupported",
]


@dataclass(frozen=True)
class DiscoveredModel:
    model_id: str
    display_name: str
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
    """Discovers and caches available Gemini models via the SDK's models.list()."""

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
    ) -> DiscoveredModel:
        req = frozenset(required_capabilities)
        if preferred_model:
            entry = self._models.get(preferred_model)
            if entry is None:
                raise ProviderError(
                    f"Requested Gemini model {preferred_model!r} is not in discovered models.",
                    code="BLOL-A003",
                )
            if not req.issubset(entry.capabilities):
                raise ProviderError(
                    f"Model {preferred_model!r} lacks required capabilities: {sorted(req - entry.capabilities)}.",
                    code="BLOL-A003",
                )
            return entry

        for entry in self._models.values():
            if entry.status in {"compatible", "tested"} and req.issubset(entry.capabilities):
                return entry

        raise ProviderError(
            "No discovered Gemini model satisfies the required capabilities.",
            code="BLOL-A003",
        )
