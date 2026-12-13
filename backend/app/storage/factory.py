"""Storage factory enforcing PostgreSQL BYTEA storage in production."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import Settings
from .base import ObjectStorageProvider
from .exceptions import StorageError
from .local import LocalStorageProvider
from .postgres import PostgresBlobStorageProvider


def create_storage_provider(
    settings: Settings,
    *,
    session: AsyncSession | None = None,
    user_id: uuid.UUID | None = None,
) -> ObjectStorageProvider:
    """Resolve the configured storage provider.

    In production, refuses to fall back to ephemeral local disk and requires
    PostgreSQL BYTEA storage with an active database session.
    """
    backend = getattr(settings, "file_storage_backend", "postgres")
    if settings.environment == "production" and backend != "postgres":
        raise StorageError(
            "Production uploads require BRIDGE_FILE_STORAGE_BACKEND=postgres; ephemeral local storage is forbidden in production.",
            error_code="POSTGRES_STORAGE_REQUIRED",
            status_code=503,
        )

    if backend == "postgres" or settings.environment == "production":
        if session is None:
            raise StorageError(
                "PostgreSQL file storage requires an active database session.",
                error_code="STORAGE_SESSION_REQUIRED",
                status_code=503,
            )
        return PostgresBlobStorageProvider(session, user_id=user_id)

    return LocalStorageProvider(settings.local_storage_dir)
