"""Unit tests for AI Provider Hub domain contracts and task registry."""

from __future__ import annotations

from pydantic import SecretStr

from app.ai.domain import (
    AIErrorCategory,
    AIHubError,
    AIMessage,
    AvailabilityStatus,
    CapabilitySupport,
    DEFAULT_TASK_REGISTRY,
    FreeStatus,
    ModelCapabilities,
    NormalizedAIRequest,
    NormalizedAIResponse,
    NormalizedModel,
    PricingInfo,
    ProviderCredentials,
    StreamEvent,
    TokenUsage,
)
from app.ai.providers import AdapterRegistry


def test_task_registry_contains_all_ten_learning_tasks() -> None:
    expected = {
        "general_explanation",
        "section_analysis",
        "notes_reconstruction",
        "mathematical_reasoning",
        "quiz_generation",
        "image_learning",
        "concept_conversation",
        "revision_planning",
        "knowledge_connections",
        "practice_evaluation",
    }
    registered = {t.task_id for t in DEFAULT_TASK_REGISTRY.list_tasks()}
    assert expected.issubset(registered)
    image_task = DEFAULT_TASK_REGISTRY.get("image_learning")
    assert image_task is not None
    assert "image" in image_task.required_input_modalities
    assert "vision" in image_task.required_capabilities


def test_error_taxonomy_retry_classification() -> None:
    assert AIHubError("bad key", category=AIErrorCategory.INVALID_API_KEY).retryable is False
    assert AIHubError("no quota", category=AIErrorCategory.INSUFFICIENT_QUOTA).retryable is False
    assert AIHubError("unsupported", category=AIErrorCategory.CAPABILITY_UNSUPPORTED).retryable is False
    assert AIHubError("rate limit", category=AIErrorCategory.RATE_LIMIT).retryable is True
    assert AIHubError("server 503", category=AIErrorCategory.SERVER_ERROR).retryable is True


def test_normalized_model_preserves_tristate_capabilities_and_secret_redaction() -> None:
    model = NormalizedModel(
        provider="openrouter",
        model_id="meta-llama/llama-3.3-70b-instruct:free",
        display_name="Llama 3.3 70B Instruct",
        model_organization="meta-llama",
        context_window=131072,
        capabilities=ModelCapabilities(
            vision=CapabilitySupport.UNSUPPORTED,
            structured_output=CapabilitySupport.UNKNOWN,
            streaming=CapabilitySupport.SUPPORTED,
        ),
        pricing=PricingInfo(input_per_million=0.0, output_per_million=0.0),
        free_status=FreeStatus.VERIFIED_ZERO_TOKEN_PRICING,
        availability=AvailabilityStatus.LISTED,
    )
    assert model.capabilities.structured_output == CapabilitySupport.UNKNOWN
    assert model.free_status == FreeStatus.VERIFIED_ZERO_TOKEN_PRICING

    creds = ProviderCredentials(provider="openrouter", api_key=SecretStr("sk-or-secret-test-key"))
    assert "sk-or-secret-test-key" not in repr(creds)

    req = NormalizedAIRequest(
        task_id="general_explanation",
        request_id="req-1",
        messages=[AIMessage(role="user", content="Explain Newton's second law.")],
    )
    resp = NormalizedAIResponse(
        request_id=req.request_id,
        task_id=req.task_id,
        provider="openrouter",
        model_id=model.model_id,
        content="F = ma",
        usage=TokenUsage(input_tokens=10, output_tokens=5, total_tokens=15),
    )
    ev = StreamEvent(type="delta", request_id="req-1", content="F = ma")
    assert resp.usage.total_tokens == 15
    assert ev.type == "delta"
    assert AdapterRegistry().list_providers() == []
