"""Core AI Provider Hub domain contracts."""

from .errors import AIErrorCategory, AIHubError
from .models import (
    AvailabilityStatus,
    CapabilitySupport,
    FreeStatus,
    LifecycleStatus,
    ModelCapabilities,
    ModelCataloguePage,
    NormalizedModel,
    PricingInfo,
    ProviderId,
)
from .requests import (
    AIMessage,
    CredentialValidationResult,
    NormalizedAIRequest,
    ProviderCredentials,
    ResponseFormatType,
)
from .responses import (
    FallbackInfo,
    NormalizedAIResponse,
    StreamEvent,
    TokenUsage,
)
from .tasks import DEFAULT_TASK_REGISTRY, TaskDefinition, TaskRegistry

__all__ = [
    "AIErrorCategory",
    "AIHubError",
    "AIMessage",
    "AvailabilityStatus",
    "CapabilitySupport",
    "CredentialValidationResult",
    "DEFAULT_TASK_REGISTRY",
    "FallbackInfo",
    "FreeStatus",
    "LifecycleStatus",
    "ModelCapabilities",
    "ModelCataloguePage",
    "NormalizedAIRequest",
    "NormalizedAIResponse",
    "NormalizedModel",
    "PricingInfo",
    "ProviderCredentials",
    "ProviderId",
    "ResponseFormatType",
    "StreamEvent",
    "TaskDefinition",
    "TaskRegistry",
    "TokenUsage",
]
