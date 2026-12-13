"""Tests for storage provider factory and LocalStorageProvider."""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.storage import (
    LocalStorageProvider,
    StorageError,
    build_tenant_object_key,
    create_storage_provider,
)


def test_local_storage_provider_lifecycle(tmp_path: Path) -> None:
    async def _run() -> None:
        prov = LocalStorageProvider(tmp_path)
        uid = uuid.uuid4()
        sid = uuid.uuid4()
        key = build_tenant_object_key(user_id=uid, source_id=sid, version=1, filename="notes.pdf")
        data = b"%PDF-1.4\nhello world"

        ref = await prov.put_object(key=key, data=data, content_type="application/pdf")
        assert ref.provider == "local_fs"
        assert ref.size_bytes == len(data)
        assert await prov.exists(key=key) is True
        assert await prov.get_object(key=key) == data

        meta = await prov.head_object(key=key)
        assert meta.size_bytes == len(data)

        await prov.delete_object(key=key)
        assert await prov.exists(key=key) is False

    asyncio.run(_run())


def test_storage_factory_refuses_ephemeral_local_in_production(tmp_path: Path) -> None:
    prod_settings = Settings(
        environment="production",
        database_url="postgresql+asyncpg://u:p@localhost/db",
        jwt_secret_key=SecretStr("prod-secret-long-enough"),
        file_storage_backend="local",
    )
    with pytest.raises(StorageError) as exc:
        create_storage_provider(prod_settings)
    assert exc.value.error_code == "POSTGRES_STORAGE_REQUIRED"

    dev_settings = Settings(
        environment="development",
        file_storage_backend="local",
        local_storage_dir=str(tmp_path),
    )
    local_prov = create_storage_provider(dev_settings)
    assert isinstance(local_prov, LocalStorageProvider)
