"""Provider-independent persistent object storage interface and tenant key builder."""

from __future__ import annotations

import hashlib
import re
import uuid
from abc import abstractmethod
from pathlib import Path

from ..services.storage_service import FileStorageReference, ObjectStorageInterface
from .exceptions import StorageError
from .models import ObjectMetadata

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_object_name(filename: str) -> str:
    base = Path(filename or "material.bin").name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._") or "material.bin"
    return cleaned[:120]


def build_tenant_object_key(
    *,
    user_id: uuid.UUID | str,
    source_id: uuid.UUID | str,
    version: int = 1,
    filename: str,
) -> str:
    """Build deterministic, traversal-safe tenant-isolated object key."""
    safe_name = sanitize_object_name(filename)
    uid = str(user_id).strip()
    sid = str(source_id).strip()
    if not uid or not sid or "/" in uid or "/" in sid or ".." in uid or ".." in sid:
        raise StorageError("Invalid tenant/source identifier for object key.", error_code="INVALID_STORAGE_KEY", status_code=400)
    return f"users/{uid}/sources/{sid}/v{max(1, version)}/{safe_name}"


def validate_storage_key(key: str) -> str:
    if not key or key.startswith("/") or key.startswith("\\") or ".." in Path(key).parts:
        raise StorageError("Invalid storage key.", error_code="INVALID_STORAGE_KEY", status_code=400)
    return key


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ObjectStorageProvider(ObjectStorageInterface):
    """Extended provider-independent persistent object storage interface."""

    provider_name: str = "unknown"

    @abstractmethod
    async def head_object(self, *, key: str) -> ObjectMetadata: ...

    @abstractmethod
    async def generate_presigned_download_url(
        self, *, key: str, expires_seconds: int = 300
    ) -> str | None: ...

    @abstractmethod
    async def generate_presigned_upload_url(
        self, *, key: str, content_type: str, expires_seconds: int = 300
    ) -> str | None: ...


__all__ = [
    "FileStorageReference",
    "ObjectMetadata",
    "ObjectStorageProvider",
    "build_tenant_object_key",
    "compute_sha256",
    "sanitize_object_name",
    "validate_storage_key",
]
