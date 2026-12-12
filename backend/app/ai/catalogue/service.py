"""Dynamic Model Catalogue Service with caching, filtering, and stale-data preservation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from ..domain.models import (
    CapabilitySupport,
    FreeStatus,
    LifecycleStatus,
    NormalizedModel,
    ProviderId,
)
from ..domain.requests import ProviderCredentials
from ..providers.base import AdapterRegistry


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class RefreshStatus:
    provider: ProviderId
    last_attempt_at: datetime | None = None
    last_success_at: datetime | None = None
    last_error: str | None = None
    model_count: int = 0
    is_stale: bool = True


class ModelCatalogueService:
    """Manages normalised model metadata across providers without erasing good cache on errors."""

    def __init__(
        self,
        adapters: AdapterRegistry,
        *,
        cache_ttl_seconds: int = 3600,
    ) -> None:
        self._adapters = adapters
        self._cache_ttl = timedelta(seconds=max(60, cache_ttl_seconds))
        self._models_by_key: dict[tuple[ProviderId, str], NormalizedModel] = {}
        self._status_by_provider: dict[ProviderId, RefreshStatus] = {
            p: RefreshStatus(provider=p) for p in ("gemini", "anthropic", "openrouter")
        }

    def upsert_models(self, models: list[NormalizedModel]) -> None:
        for m in models:
            self._models_by_key[(m.provider, m.model_id)] = m

    def get_model(self, provider: ProviderId, model_id: str) -> NormalizedModel | None:
        return self._models_by_key.get((provider, model_id))

    def get_refresh_status(self) -> dict[ProviderId, RefreshStatus]:
        now = _utcnow()
        for st in self._status_by_provider.values():
            st.is_stale = (
                st.last_success_at is None or (now - st.last_success_at) > self._cache_ttl
            )
        return dict(self._status_by_provider)

    async def refresh_provider(
        self,
        provider: ProviderId,
        credentials: ProviderCredentials | None = None,
    ) -> RefreshStatus:
        adapter = self._adapters.get(provider)
        status = self._status_by_provider.setdefault(provider, RefreshStatus(provider=provider))
        status.last_attempt_at = _utcnow()
        if adapter is None:
            status.last_error = f"No adapter registered for provider '{provider}'."
            status.is_stale = True
            return status

        collected: dict[str, NormalizedModel] = {}
        cursor: str | None = None
        try:
            for _ in range(25):  # safety bound against infinite pagination
                page = await adapter.list_models(credentials, cursor=cursor)
                for m in page.models:
                    collected[m.model_id] = m
                if not page.next_cursor or page.next_cursor == cursor:
                    break
                cursor = page.next_cursor
        except Exception as exc:
            # Preserve existing cached models; only record error and staleness.
            status.last_error = str(exc)
            status.is_stale = True
            return status

        now = _utcnow()
        for m in collected.values():
            m.last_refreshed_at = now
            self._models_by_key[(provider, m.model_id)] = m

        status.last_success_at = now
        status.last_error = None
        status.model_count = sum(1 for (p, _) in self._models_by_key if p == provider)
        status.is_stale = False
        return status

    def query_models(
        self,
        *,
        provider: ProviderId | None = None,
        search: str | None = None,
        free_only: bool | None = None,
        free_status: FreeStatus | None = None,
        input_modality: str | None = None,
        output_modality: str | None = None,
        capability: str | None = None,
        min_context: int | None = None,
        max_input_price: float | None = None,
        lifecycle: LifecycleStatus | None = None,
        sort_by: str = "name",
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[NormalizedModel], int]:
        items = list(self._models_by_key.values())

        if provider:
            items = [m for m in items if m.provider == provider]
        if search and search.strip():
            q = search.strip().lower()
            items = [
                m
                for m in items
                if q in m.model_id.lower()
                or q in m.display_name.lower()
                or q in m.model_organization.lower()
                or (m.description and q in m.description.lower())
            ]
        if free_only is True:
            items = [
                m for m in items if m.free_status == FreeStatus.VERIFIED_ZERO_TOKEN_PRICING
            ]
        if free_status:
            items = [m for m in items if m.free_status == free_status]
        if input_modality:
            mod = input_modality.lower()
            items = [m for m in items if mod in [x.lower() for x in m.input_modalities]]
        if output_modality:
            mod = output_modality.lower()
            items = [m for m in items if mod in [x.lower() for x in m.output_modalities]]
        if capability:
            cap = capability.lower()
            items = [
                m
                for m in items
                if getattr(m.capabilities, cap, None) == CapabilitySupport.SUPPORTED
            ]
        if min_context is not None:
            items = [m for m in items if (m.context_window or 0) >= min_context]
        if max_input_price is not None:
            items = [
                m
                for m in items
                if m.pricing.input_per_million is not None
                and m.pricing.input_per_million <= max_input_price
            ]
        if lifecycle:
            items = [m for m in items if m.lifecycle == lifecycle]

        # Deterministic sorting; unknown pricing is always pushed to the end.
        if sort_by == "context":
            items.sort(key=lambda m: -(m.context_window or 0))
        elif sort_by == "input_price":
            items.sort(
                key=lambda m: (
                    m.pricing.input_per_million is None,
                    m.pricing.input_per_million if m.pricing.input_per_million is not None else float("inf"),
                    m.display_name.lower(),
                )
            )
        elif sort_by == "output_price":
            items.sort(
                key=lambda m: (
                    m.pricing.output_per_million is None,
                    m.pricing.output_per_million if m.pricing.output_per_million is not None else float("inf"),
                    m.display_name.lower(),
                )
            )
        elif sort_by == "provider":
            items.sort(key=lambda m: (m.provider, m.display_name.lower()))
        else:
            items.sort(key=lambda m: (m.display_name.lower(), m.model_id.lower()))

        total = len(items)
        safe_size = max(1, min(page_size, 200))
        safe_page = max(1, page)
        start = (safe_page - 1) * safe_size
        return items[start : start + safe_size], total
