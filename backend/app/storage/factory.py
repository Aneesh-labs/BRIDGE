"""Object storage factory enforcing persistent cloud storage in production."""

from __future__ import annotations

from ..core.config import Settings
from .base import ObjectStorageProvider
from .exceptions import StorageError
from .local import LocalStorageProvider
from .s3 import S3ObjectStorageProvider


def create_storage_provider(
    settings: Settings,
    *,
    s3_client: object | None = None,
) -> ObjectStorageProvider:
    """Resolve the configured ObjectStorageProvider.

    In production, refuses to fall back to ephemeral local disk unless explicitly
    configured for S3-compatible persistent object storage.
    """
    if settings.storage_backend == "s3":
        missing: list[str] = []
        if not settings.s3_bucket:
            missing.append("S3_BUCKET")
        if s3_client is None:
            if not settings.s3_access_key_id:
                missing.append("S3_ACCESS_KEY_ID")
            if not settings.s3_secret_access_key:
                missing.append("S3_SECRET_ACCESS_KEY")
        if missing:
            raise StorageError(
                f"Persistent S3 storage is missing required settings: {', '.join(missing)}.",
                error_code="OBJECT_STORAGE_NOT_CONFIGURED",
                status_code=503,
            )
        return S3ObjectStorageProvider(
            bucket=settings.s3_bucket or "",
            endpoint_url=settings.s3_endpoint_url,
            region_name=settings.s3_region,
            access_key_id=(
                settings.s3_access_key_id.get_secret_value()
                if settings.s3_access_key_id
                else None
            ),
            secret_access_key=(
                settings.s3_secret_access_key.get_secret_value()
                if settings.s3_secret_access_key
                else None
            ),
            public_base_url=settings.s3_public_base_url,
            client=s3_client,
        )

    if settings.environment == "production":
        raise StorageError(
            "Production uploads require STORAGE_BACKEND=s3 with S3_* credentials; ephemeral local storage is forbidden in production.",
            error_code="OBJECT_STORAGE_NOT_CONFIGURED",
            status_code=503,
        )

    return LocalStorageProvider(settings.local_storage_dir)
