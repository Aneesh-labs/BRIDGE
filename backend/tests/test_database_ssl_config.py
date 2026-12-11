"""Regression tests for Neon/libpq SSL URL normalization and readiness logging."""

from __future__ import annotations

import asyncio
import logging

import pytest

from backend.app.core.config import Settings
from backend.app.db.session import DatabaseManager, prepare_asyncpg_url_and_connect_args


def test_prepare_asyncpg_url_strips_sslmode_and_channel_binding() -> None:
    raw = "postgresql+asyncpg://user:supersecret@ep-demo-pooler.us-east-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
    clean_url, connect_args = prepare_asyncpg_url_and_connect_args(raw)
    assert clean_url == "postgresql+asyncpg://user:supersecret@ep-demo-pooler.us-east-1.aws.neon.tech/neondb"
    assert connect_args == {"ssl": "require"}


def test_prepare_asyncpg_url_preserves_other_params_and_disable_ssl() -> None:
    raw = "postgresql+asyncpg://u:p@localhost:5432/db?sslmode=disable&application_name=bridge"
    clean_url, connect_args = prepare_asyncpg_url_and_connect_args(raw)
    assert clean_url == "postgresql+asyncpg://u:p@localhost:5432/db?application_name=bridge"
    assert connect_args == {"ssl": False}


def test_database_manager_does_not_raise_typeerror_for_neon_sslmode(caplog: pytest.LogCaptureFixture) -> None:
    async def _run() -> tuple[bool, str]:
        settings = Settings(
            database_url="postgresql://user:supersecret@127.0.0.1:59999/neondb?sslmode=require&channel_binding=require",
        )
        manager = DatabaseManager(settings)
        try:
            with caplog.at_level(logging.ERROR, logger="backend.app.db.session"):
                return await manager.check_connection()
        finally:
            await manager.dispose()

    ok, detail = asyncio.run(_run())
    assert ok is False
    assert "TypeError" not in detail
    assert "supersecret" not in detail
    assert "Database readiness check failed" in caplog.text
    assert "supersecret" not in caplog.text


def test_asyncpg_receives_ssl_and_no_libpq_params(monkeypatch: pytest.MonkeyPatch) -> None:
    captured_kwargs: dict[str, object] = {}

    async def fake_connect(*args: object, **kwargs: object) -> None:
        captured_kwargs.update(kwargs)
        raise ConnectionRefusedError("simulated")

    import asyncpg

    monkeypatch.setattr(asyncpg, "connect", fake_connect)

    async def _run() -> tuple[bool, str]:
        settings = Settings(
            database_url="postgresql://user:supersecret@ep-demo-pooler.us-east-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require",
        )
        manager = DatabaseManager(settings)
        try:
            assert "sslmode" not in str(manager.engine.url)
            assert "channel_binding" not in str(manager.engine.url)
            return await manager.check_connection()
        finally:
            await manager.dispose()

    ok, detail = asyncio.run(_run())
    assert ok is False
    assert "TypeError" not in detail
    assert "sslmode" not in captured_kwargs
    assert "channel_binding" not in captured_kwargs
    assert captured_kwargs.get("ssl") == "require"
