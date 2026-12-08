"""Tests for LocalObjectStorage, file validation, and fail-closed ingestion routes."""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.exceptions import AppException
from app.ingestion.validation import validate_upload
from app.main import create_app
from app.services.local_storage import LocalObjectStorage


def test_local_object_storage_atomic_write_and_traversal_protection(tmp_path: Path) -> None:
    async def _run() -> None:
        storage = LocalObjectStorage(tmp_path)
        data = b"exact-original-bytes-123"
        ref = await storage.put_object(key="users/u1/test.txt", data=data, content_type="text/plain")
        assert ref.size_bytes == len(data)
        assert await storage.exists(key="users/u1/test.txt") is True
        assert await storage.get_object(key="users/u1/test.txt") == data

        # Overwrite refused
        with pytest.raises(AppException) as exc_dup:
            await storage.put_object(key="users/u1/test.txt", data=data, content_type="text/plain")
        assert exc_dup.value.status_code == 409

        # Path traversal refused
        for bad_key in ("../escape.txt", "/etc/passwd", "a/../../escape.txt"):
            with pytest.raises(AppException) as exc_trav:
                await storage.put_object(key=bad_key, data=data, content_type="text/plain")
            assert exc_trav.value.error_code == "INVALID_STORAGE_KEY"

        await storage.delete_object(key="users/u1/test.txt")
        assert await storage.exists(key="users/u1/test.txt") is False

    asyncio.run(_run())


def test_validate_upload_signatures_limits_and_traversal() -> None:
    uid = uuid.uuid4()
    res = validate_upload(
        filename="../../notes.txt",
        content_type="text/plain",
        data=b"Hello BRIDGE",
        user_id=uid,
    )
    assert res.original_filename == "notes.txt"
    assert res.storage_key.startswith(f"users/{uid}/sources/")

    with pytest.raises(AppException) as exc_ext:
        validate_upload(filename="bad.exe", content_type="application/octet-stream", data=b"MZ", user_id=uid)
    assert exc_ext.value.status_code == 415

    with pytest.raises(AppException) as exc_sig:
        validate_upload(filename="fake.pdf", content_type="application/pdf", data=b"not-a-pdf", user_id=uid)
    assert exc_sig.value.error_code == "INVALID_FILE_SIGNATURE"

    with pytest.raises(AppException) as exc_size:
        validate_upload(filename="big.txt", content_type="text/plain", data=b"x" * 100, user_id=uid, max_bytes=50)
    assert exc_size.value.status_code == 413


def test_ingestion_routes_are_fail_closed_without_auth() -> None:
    app = create_app(Settings(environment="testing"))
    with TestClient(app) as client:
        r1 = client.post("/api/v1/materials/upload")
        r2 = client.get(f"/api/v1/materials/{uuid.uuid4()}")
    assert r1.status_code == 401
    assert r1.json()["error_code"] == "AUTHENTICATION_REQUIRED"
    assert r2.status_code == 401
