"""S3-compatible ObjectStorageProvider (Cloudflare R2, AWS S3, MinIO, etc.)."""

from __future__ import annotations

import asyncio
from typing import Any

from .base import ObjectStorageProvider, compute_sha256, validate_storage_key
from .exceptions import StorageError
from .models import FileStorageReference, ObjectMetadata


class S3ObjectStorageProvider(ObjectStorageProvider):
    """Provider-independent S3-compatible object storage backed by boto3."""

    provider_name = "s3"

    def __init__(
        self,
        *,
        bucket: str,
        endpoint_url: str | None = None,
        region_name: str = "auto",
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        public_base_url: str | None = None,
        client: Any | None = None,
    ) -> None:
        if not bucket or not bucket.strip():
            raise StorageError(
                "S3_BUCKET must be configured for S3 storage.",
                error_code="OBJECT_STORAGE_NOT_CONFIGURED",
                status_code=503,
            )
        self.bucket = bucket.strip()
        self.public_base_url = public_base_url.rstrip("/") if public_base_url else None
        if client is not None:
            self._client = client
        else:
            try:
                import boto3
                from botocore.config import Config as BotoConfig
            except ImportError as exc:
                raise StorageError(
                    "boto3 is required for S3-compatible object storage.",
                    error_code="OBJECT_STORAGE_DEPENDENCY_MISSING",
                    status_code=503,
                ) from exc
            self._client = boto3.client(
                "s3",
                endpoint_url=endpoint_url or None,
                region_name=region_name or "auto",
                aws_access_key_id=access_key_id,
                aws_secret_access_key=secret_access_key,
                config=BotoConfig(signature_version="s3v4"),
            )

    def _is_not_found(self, exc: Exception) -> bool:
        resp = getattr(exc, "response", None)
        if isinstance(resp, dict):
            code = str(((resp.get("Error") or {}).get("Code")) or "")
            status = (resp.get("ResponseMetadata") or {}).get("HTTPStatusCode")
            return code in {"404", "NoSuchKey", "NotFound"} or status == 404
        return False

    async def put_object(
        self, *, key: str, data: bytes, content_type: str
    ) -> FileStorageReference:
        safe_key = validate_storage_key(key)
        checksum = compute_sha256(data)

        def _upload() -> None:
            self._client.put_object(
                Bucket=self.bucket,
                Key=safe_key,
                Body=data,
                ContentType=content_type or "application/octet-stream",
                Metadata={"sha256": checksum},
            )

        try:
            await asyncio.to_thread(_upload)
        except StorageError:
            raise
        except Exception as exc:
            raise StorageError(
                f"Failed to upload object to S3 storage: {type(exc).__name__}.",
                error_code="STORAGE_UPLOAD_FAILED",
                status_code=502,
            ) from exc

        return FileStorageReference(
            storage_key=safe_key,
            provider=self.provider_name,
            checksum=checksum,
            size_bytes=len(data),
        )

    async def get_object(self, *, key: str) -> bytes:
        safe_key = validate_storage_key(key)

        def _download() -> bytes:
            resp = self._client.get_object(Bucket=self.bucket, Key=safe_key)
            body = resp["Body"]
            return bytes(body.read())

        try:
            return await asyncio.to_thread(_download)
        except Exception as exc:
            if self._is_not_found(exc):
                raise StorageError(
                    "Stored object not found.",
                    error_code="STORAGE_OBJECT_NOT_FOUND",
                    status_code=404,
                ) from exc
            raise StorageError(
                f"Failed to download object from S3 storage: {type(exc).__name__}.",
                error_code="STORAGE_DOWNLOAD_FAILED",
                status_code=502,
            ) from exc

    async def delete_object(self, *, key: str) -> None:
        safe_key = validate_storage_key(key)

        def _delete() -> None:
            self._client.delete_object(Bucket=self.bucket, Key=safe_key)

        try:
            await asyncio.to_thread(_delete)
        except Exception as exc:
            raise StorageError(
                f"Failed to delete object from S3 storage: {type(exc).__name__}.",
                error_code="STORAGE_DELETE_FAILED",
                status_code=502,
            ) from exc

    async def exists(self, *, key: str) -> bool:
        try:
            await self.head_object(key=key)
            return True
        except StorageError as exc:
            if exc.status_code == 404:
                return False
            raise

    async def head_object(self, *, key: str) -> ObjectMetadata:
        safe_key = validate_storage_key(key)

        def _head() -> dict[str, Any]:
            return dict(self._client.head_object(Bucket=self.bucket, Key=safe_key))

        try:
            res = await asyncio.to_thread(_head)
        except Exception as exc:
            if self._is_not_found(exc):
                raise StorageError(
                    "Stored object not found.",
                    error_code="STORAGE_OBJECT_NOT_FOUND",
                    status_code=404,
                ) from exc
            raise StorageError(
                f"Failed to inspect object metadata: {type(exc).__name__}.",
                error_code="STORAGE_HEAD_FAILED",
                status_code=502,
            ) from exc

        meta = res.get("Metadata") or {}
        return ObjectMetadata(
            storage_key=safe_key,
            provider=self.provider_name,
            size_bytes=int(res.get("ContentLength") or 0),
            content_type=res.get("ContentType"),
            checksum=meta.get("sha256"),
            etag=str(res.get("ETag") or "").strip('"') or None,
            last_modified=res.get("LastModified"),
        )

    async def generate_presigned_download_url(
        self, *, key: str, expires_seconds: int = 300
    ) -> str | None:
        safe_key = validate_storage_key(key)

        def _sign() -> str:
            return str(
                self._client.generate_presigned_url(
                    "get_object",
                    Params={"Bucket": self.bucket, "Key": safe_key},
                    ExpiresIn=max(30, min(expires_seconds, 3600)),
                )
            )

        return await asyncio.to_thread(_sign)

    async def generate_presigned_upload_url(
        self, *, key: str, content_type: str, expires_seconds: int = 300
    ) -> str | None:
        safe_key = validate_storage_key(key)

        def _sign() -> str:
            return str(
                self._client.generate_presigned_url(
                    "put_object",
                    Params={
                        "Bucket": self.bucket,
                        "Key": safe_key,
                        "ContentType": content_type or "application/octet-stream",
                    },
                    ExpiresIn=max(30, min(expires_seconds, 3600)),
                )
            )

        return await asyncio.to_thread(_sign)
