"""Tests for persistent object storage (LocalStorageProvider, S3ObjectStorageProvider, factory, tenant keys)."""

from __future__ import annotations

import asyncio
import io
import uuid
from typing import Any

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.storage import (
    LocalStorageProvider,
    S3ObjectStorageProvider,
    StorageError,
    build_tenant_object_key,
    compute_sha256,
    create_storage_provider,
)


class _FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], dict[str, Any]] = {}

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, ContentType: str, Metadata: dict[str, str]) -> None:
        self.objects[(Bucket, Key)] = {
            "Body": Body,
            "ContentType": ContentType,
            "Metadata": Metadata,
            "ContentLength": len(Body),
            "ETag": '"fake-etag"',
        }

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        obj = self.objects.get((Bucket, Key))
        if obj is None:
            raise _FakeNotFoundError()
        return {"Body": io.BytesIO(obj["Body"])}

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        obj = self.objects.get((Bucket, Key))
        if obj is None:
            raise _FakeNotFoundError()
        return {
            "ContentLength": obj["ContentLength"],
            "ContentType": obj["ContentType"],
            "Metadata": obj["Metadata"],
            "ETag": obj["ETag"],
        }

    def delete_object(self, *, Bucket: str, Key: str) -> None:
        self.objects.pop((Bucket, Key), None)

    def generate_presigned_url(self, ClientMethod: str, *, Params: dict[str, Any], ExpiresIn: int) -> str:
        return f"https://s3.example/{Params['Bucket']}/{Params['Key']}?method={ClientMethod}&exp={ExpiresIn}"


class _FakeNotFoundError(Exception):
    def __init__(self) -> None:
        super().__init__("NoSuchKey")
        self.response = {"Error": {"Code": "NoSuchKey"}, "ResponseMetadata": {"HTTPStatusCode": 404}}


def test_tenant_key_sanitization_and_traversal_block() -> None:
    key = build_tenant_object_key(
        user_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        source_id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
        version=2,
        filename="../../evil folder/Ch 5 Mixtures?.pdf",
    )
    assert key.startswith("users/11111111-1111-1111-1111-111111111111/sources/22222222-2222-2222-2222-222222222222/v2/")
    assert ".." not in key


def test_local_storage_provider_roundtrip(tmp_path: Any) -> None:
    async def _run() -> None:
        store = LocalStorageProvider(tmp_path)
        ref = await store.put_object(key="users/u1/test.txt", data=b"hello bridge", content_type="text/plain")
        assert ref.provider == "local_fs"
        assert ref.checksum == compute_sha256(b"hello bridge")
        assert await store.exists(key="users/u1/test.txt") is True
        assert await store.get_object(key="users/u1/test.txt") == b"hello bridge"
        meta = await store.head_object(key="users/u1/test.txt")
        assert meta.size_bytes == 12
        await store.delete_object(key="users/u1/test.txt")
        assert await store.exists(key="users/u1/test.txt") is False

    asyncio.run(_run())


def test_s3_storage_provider_with_mock_client() -> None:
    async def _run() -> None:
        fake = _FakeS3Client()
        store = S3ObjectStorageProvider(
            bucket="bridge-prod",
            endpoint_url="https://r2.example.com",
            client=fake,
        )
        data = b"%PDF-1.4\n%test"
        ref = await store.put_object(key="users/u1/sources/s1/v1/notes.pdf", data=data, content_type="application/pdf")
        assert ref.provider == "s3"
        assert await store.exists(key="users/u1/sources/s1/v1/notes.pdf") is True
        assert await store.get_object(key="users/u1/sources/s1/v1/notes.pdf") == data
        head = await store.head_object(key="users/u1/sources/s1/v1/notes.pdf")
        assert head.checksum == compute_sha256(data)
        url = await store.generate_presigned_download_url(key="users/u1/sources/s1/v1/notes.pdf")
        assert url is not None and "bridge-prod" in url
        await store.delete_object(key="users/u1/sources/s1/v1/notes.pdf")
        assert await store.exists(key="users/u1/sources/s1/v1/notes.pdf") is False

    asyncio.run(_run())


def test_storage_factory_refuses_ephemeral_local_in_production() -> None:
    prod_settings = Settings(
        environment="production",
        database_url="postgresql+asyncpg://u:p@localhost/db",
        jwt_secret_key=SecretStr("prod-secret-long-enough"),
        storage_backend="local",
    )
    with pytest.raises(StorageError) as exc:
        create_storage_provider(prod_settings)
    assert exc.value.error_code == "OBJECT_STORAGE_NOT_CONFIGURED"

    s3_settings = Settings(
        environment="production",
        database_url="postgresql+asyncpg://u:p@localhost/db",
        jwt_secret_key=SecretStr("prod-secret-long-enough"),
        storage_backend="s3",
        s3_bucket="bridge-prod",
    )
    prov = create_storage_provider(s3_settings, s3_client=_FakeS3Client())
    assert prov.provider_name == "s3"
