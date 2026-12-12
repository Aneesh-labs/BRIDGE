"""Provider adapter protocol and registry."""

from __future__ import annotations

from typing import AsyncIterator, Protocol, runtime_checkable

from ..domain import (
    CredentialValidationResult,
    ModelCataloguePage,
    NormalizedAIRequest,
    NormalizedAIResponse,
    NormalizedModel,
    ProviderCredentials,
    ProviderId,
    StreamEvent,
)


@runtime_checkable
class AIProviderAdapter(Protocol):
    """Protocol implemented by every external AI provider adapter."""

    provider_id: ProviderId

    async def validate_credentials(
        self,
        credentials: ProviderCredentials,
    ) -> CredentialValidationResult: ...

    async def list_models(
        self,
        credentials: ProviderCredentials | None = None,
        *,
        cursor: str | None = None,
    ) -> ModelCataloguePage: ...

    async def get_model(
        self,
        model_id: str,
        credentials: ProviderCredentials | None = None,
    ) -> NormalizedModel | None: ...

    async def generate(
        self,
        request: NormalizedAIRequest,
        credentials: ProviderCredentials,
        *,
        model_id: str,
    ) -> NormalizedAIResponse: ...

    async def stream(
        self,
        request: NormalizedAIRequest,
        credentials: ProviderCredentials,
        *,
        model_id: str,
    ) -> AsyncIterator[StreamEvent]: ...


class AdapterRegistry:
    """Registry mapping provider IDs to concrete adapter instances."""

    def __init__(self) -> None:
        self._adapters: dict[ProviderId, AIProviderAdapter] = {}

    def register(self, adapter: AIProviderAdapter) -> None:
        self._adapters[adapter.provider_id] = adapter

    def get(self, provider_id: ProviderId) -> AIProviderAdapter | None:
        return self._adapters.get(provider_id)

    def list_providers(self) -> list[ProviderId]:
        return list(self._adapters.keys())
