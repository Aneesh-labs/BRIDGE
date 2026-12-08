"""Tests for /api/v1/health/ready database readiness endpoint."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_readiness_returns_503_when_db_unconfigured() -> None:
    app = create_app(Settings(environment="testing", database_url=None))
    with TestClient(app) as client:
        resp = client.get("/api/v1/health/ready")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "not_ready"
    assert body["database"] == "unconfigured"


def test_readiness_returns_200_when_db_connected(monkeypatch) -> None:
    app = create_app(Settings(environment="testing", database_url=None))

    async def _fake_check() -> tuple[bool, str]:
        return True, "ok"

    monkeypatch.setattr(app.state.db_manager, "check_connection", _fake_check)
    with TestClient(app) as client:
        resp = client.get("/api/v1/health/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready"
    assert body["database"] == "connected"


def test_readiness_returns_503_when_db_unreachable_without_leaking_url(monkeypatch) -> None:
    app = create_app(
        Settings(
            environment="testing",
            database_url="postgresql+asyncpg://secret_user:secret_pass@localhost:5432/bridge",
        )
    )

    async def _fake_fail() -> tuple[bool, str]:
        return False, "Database connection failed (ConnectionRefusedError)."

    monkeypatch.setattr(app.state.db_manager, "check_connection", _fake_fail)
    with TestClient(app) as client:
        resp = client.get("/api/v1/health/ready")
    assert resp.status_code == 503
    assert "secret_pass" not in resp.text
    assert resp.json()["database"] == "unreachable"
