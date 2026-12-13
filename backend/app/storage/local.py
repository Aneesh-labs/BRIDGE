"""Local filesystem ObjectStorageProvider for development and testing."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path

from ..services.local_storage import LocalObjectStorage
from .base import ObjectStorageProvider, compute_sha256, validate_storage_key
from .exceptions import StorageError
from .models import FileStorageReference, ObjectMetadata


class LocalStorageProvider(ObjectStorageProvider):
    """Thread-offloaded local filesystem object storage provider."""

    provider_name = "local_fs"

    def __init__(self, base_dir: Path | str) -> None:
        self._inner = LocalObjectStorage(base_dir)
        self.base_dir = self._inner.base_dir

    async def put_object(
        self, *, key: str, data: bytes, content_type: str
    ) -> FileStorageReference:
        validate_storage_key(key)
        return await asyncio.to_thread(
            self._put_sync, key=key, data=data, content_type=content_type
        )

    def _put_sync(self, *, key: str, data: bytes, content_type: str) -> FileStorageReference:
        # Delegate to existing atomic LocalObjectStorage write
        import asyncio as _aio

        loop = _aio.new_event_loop()
        try:
            return loop.run_until_complete(
                self._inner.put_object(key=key, data=data, content_type=content_type)
            )
        finally:
            loop.close()

    async def get_object(self, *, key: str) -> bytes:
        validate_storage_key(key)
        return await self._inner.get_object(key=key)

    async def delete_object(self, *, key: str) -> None:
        validate_storage_key(key)
        await self._inner.delete_object(key=key)

    async def exists(self, *, key: str) -> bool:
        validate_storage_key(key)
        return await self._inner.exists(key=key)

    async def head_object(self, *, key: str) -> ObjectMetadata:
        validate_storage_key(key)
        target = self._inner._safe_path(key)
        if not target.is_file():
            raise StorageError(
                "Stored object not found.",
                error_code="STORAGE_OBJECT_NOT_FOUND",
                status_code=404,
            )
        stat = target.stat()
        checksum = compute_sha256(target.read_bytes())
        return ObjectMetadata(
            storage_key=key,
            provider=self.provider_name,
            size_bytes=stat.st_size,
            checksum=checksum,
            last_modified=datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
        )

    async def generate_presigned_download_url(
        self, *, key: str, expires_seconds: int = 300
    ) -> str | None:
        return None

    async def generate_presigned_upload_url(
        self, *, key: str, content_type: str, expires_seconds: int = 300
    ) -> str | None:
        return None
