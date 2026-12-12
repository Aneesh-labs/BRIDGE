"""Provider-independent normalized model, capability, and pricing contracts."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field

ProviderId = Literal["gemini", "anthropic", "openrouter"]


class CapabilitySupport(StrEnum):
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"


class FreeStatus(StrEnum):
    VERIFIED_ZERO_TOKEN_PRICING = "verified_zero_token_pricing"
    PAID = "paid"
    UNKNOWN = "unknown"


class AvailabilityStatus(StrEnum):
    LISTED = "listed"
    VERIFIED_ACCESSIBLE = "verified_accessible"
    UNVERIFIED = "unverified"
    DEPRECATED = "deprecated"
    RETIRED = "retired"
    TEMPORARILY_UNAVAILABLE = "temporarily_unavailable"
    UNKNOWN = "unknown"


class LifecycleStatus(StrEnum):
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    RETIRED = "retired"
    UNKNOWN = "unknown"


class ModelCapabilities(BaseModel):
    vision: CapabilitySupport = CapabilitySupport.UNKNOWN
    structured_output: CapabilitySupport = CapabilitySupport.UNKNOWN
    json_schema: CapabilitySupport = CapabilitySupport.UNKNOWN
    tool_calling: CapabilitySupport = CapabilitySupport.UNKNOWN
    streaming: CapabilitySupport = CapabilitySupport.UNKNOWN
    reasoning_controls: CapabilitySupport = CapabilitySupport.UNKNOWN
    source: str = "provider_catalogue"
    confidence: Literal["high", "medium", "low"] = "medium"


class PricingInfo(BaseModel):
    input_per_million: float | None = None
    output_per_million: float | None = None
    image_per_unit: float | None = None
    request_price: float | None = None
    currency: str = "USD"
    source: str = "provider_catalogue"
    raw_pricing: dict[str, Any] = Field(default_factory=dict)
    updated_at: datetime | None = None


class NormalizedModel(BaseModel):
    provider: ProviderId
    model_id: str
    display_name: str
    description: str | None = None
    model_organization: str
    context_window: int | None = None
    maximum_output_tokens: int | None = None
    input_modalities: list[str] = Field(default_factory=lambda: ["text"])
    output_modalities: list[str] = Field(default_factory=lambda: ["text"])
    capabilities: ModelCapabilities = Field(default_factory=ModelCapabilities)
    pricing: PricingInfo = Field(default_factory=PricingInfo)
    free_status: FreeStatus = FreeStatus.UNKNOWN
    availability: AvailabilityStatus = AvailabilityStatus.LISTED
    lifecycle: LifecycleStatus = LifecycleStatus.UNKNOWN
    deprecation_date: str | None = None
    last_refreshed_at: datetime | None = None
    raw_metadata: dict[str, Any] = Field(default_factory=dict)


class ModelCataloguePage(BaseModel):
    provider: ProviderId
    models: list[NormalizedModel] = Field(default_factory=list)
    next_cursor: str | None = None
    total_count: int | None = None
