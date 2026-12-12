"""External AI provider adapters."""

from .anthropic import AnthropicAdapter
from .base import AIProviderAdapter, AdapterRegistry
from .gemini import GeminiAdapter
from .openrouter import OpenRouterAdapter


def build_default_adapter_registry(*, timeout_seconds: float = 45.0) -> AdapterRegistry:
    registry = AdapterRegistry()
    registry.register(GeminiAdapter(timeout_seconds=timeout_seconds))
    registry.register(AnthropicAdapter(timeout_seconds=timeout_seconds))
    registry.register(OpenRouterAdapter(timeout_seconds=timeout_seconds))
    return registry


__all__ = [
    "AIProviderAdapter",
    "AdapterRegistry",
    "AnthropicAdapter",
    "GeminiAdapter",
    "OpenRouterAdapter",
    "build_default_adapter_registry",
]
