"""Local filesystem implementation of ObjectStorageInterface (development & testing)."""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

from ..core.exceptions import AppException
from .storage_service import FileStorageReference, ObjectStorageInterface


class LocalObjectStorage(ObjectStorageInterface):
    """Atomic, path-traversal-safe local filesystem object storage."""

    def __init__(self, base_dir: Path | str) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, key: str) -> Path:
        if not key or key.startswith("/") or key.startswith("\\") or ".." in Path(key).parts:
            raise AppException(
                "Invalid storage key.",
                error_code="INVALID_STORAGE_KEY",
                status_code=400,
            )
        resolved = (self.base_dir / key).resolve()
        try:
            resolved.relative_to(self.base_dir)
        except ValueError as exc:
            raise AppException(
                "Storage key escapes base directory.",
                error_code="INVALID_STORAGE_KEY",
                status_code=400,
            ) from exc
        return resolved

    async def put_object(
        self, *, key: str, data: bytes, content_type: str
    ) -> FileStorageReference:
        target = self._safe_path(key)
        if target.exists():
            raise AppException(
                "Storage key already exists; refusing to overwrite.",
                error_code="STORAGE_KEY_EXISTS",
                status_code=409,
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=".tmp_")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.replace(tmp_name, target)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
        checksum = hashlib.sha256(data).hexdigest()
        return FileStorageReference(
            storage_key=key,
            provider="local_fs",
            checksum=checksum,
            size_bytes=len(data),
        )

    async def get_object(self, *, key: str) -> bytes:
        target = self._safe_path(key)
        if not target.is_file():
            raise AppException(
                "Stored object not found.",
                error_code="STORAGE_OBJECT_NOT_FOUND",
                status_code=404,
            )
        return target.read_bytes()

    async def delete_object(self, *, key: str) -> None:
        target = self._safe_path(key)
        if target.is_file():
            target.unlink()

    async def exists(self, *, key: str) -> bool:
        target = self._safe_path(key)
        return target.is_file()
