"""Object storage metadata contracts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from ..services.storage_service import FileStorageReference


@dataclass(frozen=True)
class ObjectMetadata:
    storage_key: str
    provider: str
    size_bytes: int
    content_type: str | None = None
    checksum: str | None = None
    etag: str | None = None
    last_modified: datetime | None = None


__all__ = ["FileStorageReference", "ObjectMetadata"]
