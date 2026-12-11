"""Tests for bcrypt password hashing, JWT tokens, and protected routes."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.core.exceptions import AppException
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db_session
from app.main import create_app


def test_password_hashing_and_jwt_roundtrip() -> None:
    hashed = hash_password("StrongPass123!")
    assert hashed != "StrongPass123!"
    assert verify_password("StrongPass123!", hashed) is True
    assert verify_password("WrongPass", hashed) is False

    with pytest.raises(AppException) as exc_weak:
        hash_password("short")
    assert exc_weak.value.error_code == "WEAK_PASSWORD"

    uid = uuid.uuid4()
    token = create_access_token(user_id=uid, email="a@b.com", secret_key="test-secret")
    assert decode_access_token(token, secret_key="test-secret") == uid

    with pytest.raises(AppException) as exc_bad:
        decode_access_token(token, secret_key="wrong-secret")
    assert exc_bad.value.status_code == 401


def test_production_rejects_default_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="BRIDGE_JWT_SECRET_KEY"):
        Settings(
            environment="production",
            database_url="postgresql+asyncpg://u:p@localhost:5432/bridge",
        )


def test_auth_me_and_protected_routes_require_bearer_token() -> None:
    app = create_app(Settings(environment="testing"))
    uid = uuid.uuid4()

    class _FakeSession:
        async def get(self, model, key):
            if key == uid:
                return SimpleNamespace(
                    id=uid,
                    email="student@bridge.edu",
                    display_name="Student",
                    account_status="active",
                )
            return None

    async def _fake_db():
        yield _FakeSession()

    app.dependency_overrides[get_db_session] = _fake_db

    with TestClient(app) as client:
        assert client.get("/api/v1/auth/me").status_code == 401
        assert client.post("/api/v1/materials/upload").status_code == 401

        token = create_access_token(
            user_id=uid,
            email="student@bridge.edu",
            secret_key=app.state.settings.jwt_secret_key.get_secret_value(),
        )
        me_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me_resp.status_code == 200
        assert me_resp.json()["email"] == "student@bridge.edu"
