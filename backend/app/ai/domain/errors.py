"""Normalized AI Provider Hub error taxonomy and retry classification."""

from __future__ import annotations

from enum import StrEnum


class AIErrorCategory(StrEnum):
    INVALID_API_KEY = "invalid_api_key"
    REVOKED_API_KEY = "revoked_api_key"
    INSUFFICIENT_QUOTA = "insufficient_quota"
    RATE_LIMIT = "rate_limit"
    BILLING_RESTRICTION = "billing_restriction"
    MODEL_NOT_FOUND = "model_not_found"
    MODEL_DEPRECATED = "model_deprecated"
    CAPABILITY_UNSUPPORTED = "capability_unsupported"
    INVALID_REQUEST = "invalid_request"
    CONTEXT_TOO_LONG = "context_too_long"
    CONTENT_POLICY = "content_policy"
    TIMEOUT = "timeout"
    NETWORK_ERROR = "network_error"
    SERVER_ERROR = "server_error"
    MALFORMED_RESPONSE = "malformed_response"
    STRUCTURED_OUTPUT_INVALID = "structured_output_invalid"
    UNKNOWN = "unknown"


_NON_RETRYABLE = frozenset(
    {
        AIErrorCategory.INVALID_API_KEY,
        AIErrorCategory.REVOKED_API_KEY,
        AIErrorCategory.INSUFFICIENT_QUOTA,
        AIErrorCategory.BILLING_RESTRICTION,
        AIErrorCategory.MODEL_NOT_FOUND,
        AIErrorCategory.MODEL_DEPRECATED,
        AIErrorCategory.CAPABILITY_UNSUPPORTED,
        AIErrorCategory.INVALID_REQUEST,
        AIErrorCategory.CONTEXT_TOO_LONG,
        AIErrorCategory.CONTENT_POLICY,
    }
)


class AIHubError(Exception):
    """Structured error raised by adapters, routing, credentials, or gateway."""

    def __init__(
        self,
        message: str,
        *,
        category: AIErrorCategory = AIErrorCategory.UNKNOWN,
        provider: str | None = None,
        model_id: str | None = None,
        status_code: int | None = None,
        retry_after_seconds: float | None = None,
        retryable: bool | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.category = category
        self.provider = provider
        self.model_id = model_id
        self.status_code = status_code
        self.retry_after_seconds = retry_after_seconds
        self.retryable = (
            retryable if retryable is not None else (category not in _NON_RETRYABLE)
        )
