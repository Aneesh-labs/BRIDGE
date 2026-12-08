"""Shared FastAPI dependencies (authentication & settings)."""

from __future__ import annotations

import uuid

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..core.config import Settings, get_settings
from ..core.exceptions import AppException
from ..core.security import decode_access_token

_bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    return getattr(request.app.state, "settings", None) or get_settings()


def get_current_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    settings: Settings = Depends(get_app_settings),
) -> uuid.UUID:
    """Verify Bearer JWT and return the authenticated user's UUID."""
    if credentials is None or not credentials.credentials:
        raise AppException(
            "Authentication is required.",
            error_code="AUTHENTICATION_REQUIRED",
            status_code=401,
        )
    return decode_access_token(
        credentials.credentials,
        secret_key=settings.jwt_secret_key.get_secret_value(),
    )
