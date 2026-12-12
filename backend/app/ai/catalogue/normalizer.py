"""Pricing and capability normalisation for AI Model Catalogue."""

from __future__ import annotations

from typing import Any

from ..domain.models import FreeStatus, PricingInfo


def _parse_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if parsed < 0.0 or parsed != parsed:  # reject negative or NaN
        return None
    return parsed


def normalize_openrouter_pricing(raw: dict[str, Any] | None) -> tuple[PricingInfo, FreeStatus]:
    """Convert OpenRouter per-token USD strings to USD per million tokens.

    A model is classified as VERIFIED_ZERO_TOKEN_PRICING only when BOTH
    input_per_million and output_per_million are explicitly verified as 0.0.
    Missing or negative pricing is never treated as free.
    """
    raw_dict = dict(raw or {})
    prompt_per_tok = _parse_float(raw_dict.get("prompt"))
    completion_per_tok = _parse_float(raw_dict.get("completion"))
    image_per_unit = _parse_float(raw_dict.get("image"))
    request_price = _parse_float(raw_dict.get("request"))

    input_per_m = round(prompt_per_tok * 1_000_000, 6) if prompt_per_tok is not None else None
    output_per_m = round(completion_per_tok * 1_000_000, 6) if completion_per_tok is not None else None

    if input_per_m is not None and output_per_m is not None:
        if input_per_m == 0.0 and output_per_m == 0.0 and (request_price in (None, 0.0)):
            free_status = FreeStatus.VERIFIED_ZERO_TOKEN_PRICING
        else:
            free_status = FreeStatus.PAID
    else:
        free_status = FreeStatus.UNKNOWN

    return (
        PricingInfo(
            input_per_million=input_per_m,
            output_per_million=output_per_m,
            image_per_unit=image_per_unit,
            request_price=request_price,
            currency="USD",
            source="openrouter_catalogue",
            raw_pricing=raw_dict,
        ),
        free_status,
    )


def classify_free_status(pricing: PricingInfo) -> FreeStatus:
    """Determine FreeStatus strictly from verified input and output token prices."""
    if pricing.input_per_million is None or pricing.output_per_million is None:
        return FreeStatus.UNKNOWN
    if pricing.input_per_million < 0 or pricing.output_per_million < 0:
        return FreeStatus.UNKNOWN
    if (
        pricing.input_per_million == 0.0
        and pricing.output_per_million == 0.0
        and (pricing.request_price is None or pricing.request_price == 0.0)
    ):
        return FreeStatus.VERIFIED_ZERO_TOKEN_PRICING
    return FreeStatus.PAID
