"""PostgreSQL BYTEA storage provider for BRIDGE original source files."""

from __future__ import annotations

import re
import uuid
from abc import ABC, abstractmethod

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from ..db.models import SourceFileBlob
from .base import ObjectStorageProvider, compute_sha256
from .exceptions import StorageError
from .models import FileStorageReference, ObjectMetadata

_PG_KEY_RE = re.compile(
    r"^(?:postgres://sources/|users/[0-9a-fA-F-]+/sources/)([0-9a-fA-F-]{36})(?:/v(\d+))?"
)


class SourceFileStorage(ABC):
    """Logical storage contract for original uploaded source files."""

    @abstractmethod
    async def save(
        self,
        *,
        source_id: uuid.UUID,
        user_id: uuid.UUID,
        content: bytes,
        mime_type: str,
        content_version: int = 1,
        sha256: str | None = None,
    ) -> FileStorageReference: ...

    @abstractmethod
    async def retrieve(
        self,
        *,
        source_id: uuid.UUID,
        user_id: uuid.UUID,
        expected_sha256: str | None = None,
        expected_version: int | None = None,
    ) -> bytes: ...

    @abstractmethod
    async def delete(self, *, source_id: uuid.UUID, user_id: uuid.UUID) -> None: ...

    @abstractmethod
    async def get_metadata(self, *, source_id: uuid.UUID, user_id: uuid.UUID) -> ObjectMetadata: ...

    @abstractmethod
    async def verify_checksum(
        self,
        *,
        source_id: uuid.UUID,
        user_id: uuid.UUID,
        expected_sha256: str | None = None,
    ) -> bool: ...


def build_postgres_storage_key(source_id: uuid.UUID | str, version: int = 1) -> str:
    return f"postgres://sources/{source_id}/v{max(1, int(version))}"


def _parse_source_id_from_key(key: str) -> tuple[uuid.UUID, int | None]:
    match = _PG_KEY_RE.match((key or "").strip())
    if not match:
        raise StorageError(
            "Invalid PostgreSQL storage key.",
            error_code="INVALID_STORAGE_KEY",
            status_code=400,
        )
    sid = uuid.UUID(match.group(1))
    ver = int(match.group(2)) if match.group(2) else None
    return sid, ver


class PostgresBlobStorageProvider(ObjectStorageProvider, SourceFileStorage):
    """Stores and retrieves original source files in Neon PostgreSQL BYTEA."""

    provider_name = "postgres_bytea"

    def __init__(self, session: AsyncSession, *, user_id: uuid.UUID | None = None) -> None:
        self._session = session
        self._default_user_id = user_id

    async def save(
        self,
        *,
        source_id: uuid.UUID,
        user_id: uuid.UUID,
        content: bytes,
        mime_type: str,
        content_version: int = 1,
        sha256: str | None = None,
    ) -> FileStorageReference:
        computed = compute_sha256(content)
        if sha256 and sha256 != computed:
            raise StorageError(
                "Uploaded file checksum mismatch during storage.",
                error_code="CHECKSUM_MISMATCH",
                status_code=422,
            )

        blob = SourceFileBlob(
            source_id=source_id,
            user_id=user_id,
            content=content,
            mime_type=mime_type,
            size_bytes=len(content),
            sha256=computed,
            content_version=max(1, int(content_version)),
        )
        self._session.add(blob)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise StorageError(
                "A file blob already exists for this source record.",
                error_code="STORAGE_OBJECT_EXISTS",
                status_code=409,
            ) from exc

        storage_key = build_postgres_storage_key(source_id, blob.content_version)
        return FileStorageReference(
            provider=self.provider_name,
            storage_key=storage_key,
            size_bytes=len(content),
            checksum=computed,
        )

    async def retrieve(
        self,
        *,
        source_id: uuid.UUID,
        user_id: uuid.UUID,
        expected_sha256: str | None = None,
        expected_version: int | None = None,
    ) -> bytes:
        stmt = (
            select(SourceFileBlob)
            .options(undefer(SourceFileBlob.content))
            .where(SourceFileBlob.source_id == source_id, SourceFileBlob.user_id == user_id)
        )
        res = await self._session.execute(stmt)
        blob = res.scalar_one_or_none()
        if blob is None:
            raise StorageError(
                "Source file binary is unavailable in database storage.",
                error_code="STORAGE_OBJECT_NOT_FOUND",
                status_code=404,
            )
        if expected_version is not None and blob.content_version != expected_version:
            raise StorageError(
                f"Source content version mismatch (expected v{expected_version}, found v{blob.content_version}).",
                error_code="CONTENT_VERSION_MISMATCH",
                status_code=409,
            )

        data = bytes(blob.content)
        actual_sha = compute_sha256(data)
        if actual_sha != blob.sha256 or (expected_sha256 and actual_sha != expected_sha256):
            raise StorageError(
                "Source file integrity check failed (SHA-256 mismatch).",
                error_code="CHECKSUM_MISMATCH",
                status_code=422,
            )
        return data

    async def delete(self, *, source_id: uuid.UUID, user_id: uuid.UUID) -> None:
        stmt = select(SourceFileBlob).where(
            SourceFileBlob.source_id == source_id, SourceFileBlob.user_id == user_id
        )
        res = await self._session.execute(stmt)
        blob = res.scalar_one_or_none()
        if blob is not None:
            await self._session.delete(blob)
            await self._session.flush()

    async def get_metadata(self, *, source_id: uuid.UUID, user_id: uuid.UUID) -> ObjectMetadata:
        stmt = select(
            SourceFileBlob.source_id,
            SourceFileBlob.mime_type,
            SourceFileBlob.size_bytes,
            SourceFileBlob.sha256,
            SourceFileBlob.content_version,
            SourceFileBlob.updated_at,
        ).where(SourceFileBlob.source_id == source_id, SourceFileBlob.user_id == user_id)
        res = await self._session.execute(stmt)
        row = res.first()
        if row is None:
            raise StorageError(
                "Source file metadata not found.",
                error_code="STORAGE_OBJECT_NOT_FOUND",
                status_code=404,
            )
        return ObjectMetadata(
            storage_key=build_postgres_storage_key(row.source_id, row.content_version),
            provider=self.provider_name,
            size_bytes=int(row.size_bytes),
            content_type=row.mime_type,
            checksum=row.sha256,
            last_modified=row.updated_at,
        )

    async def verify_checksum(
        self,
        *,
        source_id: uuid.UUID,
        user_id: uuid.UUID,
        expected_sha256: str | None = None,
    ) -> bool:
        try:
            await self.retrieve(
                source_id=source_id,
                user_id=user_id,
                expected_sha256=expected_sha256,
            )
            return True
        except StorageError as exc:
            if exc.error_code == "CHECKSUM_MISMATCH":
                return False
            raise

    async def get_user_usage_bytes(self, *, user_id: uuid.UUID) -> int:
        stmt = select(func.coalesce(func.sum(SourceFileBlob.size_bytes), 0)).where(
            SourceFileBlob.user_id == user_id
        )
        res = await self._session.execute(stmt)
        return int(res.scalar_one() or 0)

    # --- ObjectStorageProvider compatibility adapter ---
    def _require_user(self) -> uuid.UUID:
        if self._default_user_id is None:
            raise StorageError(
                "User ownership context is required for PostgreSQL blob operations.",
                error_code="STORAGE_OWNERSHIP_REQUIRED",
                status_code=400,
            )
        return self._default_user_id

    async def put_object(self, *, key: str, data: bytes, content_type: str) -> FileStorageReference:
        sid, ver = _parse_source_id_from_key(key)
        return await self.save(
            source_id=sid,
            user_id=self._require_user(),
            content=data,
            mime_type=content_type,
            content_version=ver or 1,
        )

    async def get_object(self, *, key: str) -> bytes:
        sid, ver = _parse_source_id_from_key(key)
        return await self.retrieve(
            source_id=sid,
            user_id=self._require_user(),
            expected_version=ver,
        )

    async def delete_object(self, *, key: str) -> None:
        sid, _ = _parse_source_id_from_key(key)
        await self.delete(source_id=sid, user_id=self._require_user())

    async def exists(self, *, key: str) -> bool:
        sid, _ = _parse_source_id_from_key(key)
        try:
            await self.get_metadata(source_id=sid, user_id=self._require_user())
            return True
        except StorageError as exc:
            if exc.error_code == "STORAGE_OBJECT_NOT_FOUND":
                return False
            raise

    async def head_object(self, *, key: str) -> ObjectMetadata:
        sid, _ = _parse_source_id_from_key(key)
        return await self.get_metadata(source_id=sid, user_id=self._require_user())

    async def generate_presigned_download_url(self, *, key: str, expires_seconds: int = 300) -> str | None:
        return None

    async def generate_presigned_upload_url(
        self, *, key: str, content_type: str, expires_seconds: int = 300
    ) -> str | None:
        return None
