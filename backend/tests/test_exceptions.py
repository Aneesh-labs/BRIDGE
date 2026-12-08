"""Tests for centralised exception handling."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import Settings
from app.core.exceptions import AppException
from app.main import create_app


class _SamplePayload(BaseModel):
    count: int


def _build_test_app(environment: str = "production") -> TestClient:
    db_url = "postgresql+asyncpg://user:pass@localhost:5432/bridge" if environment == "production" else None
    settings = Settings(
        environment=environment,
        log_level="CRITICAL",
        database_url=db_url,
        jwt_secret_key="prod-test-secret",
    )
    app = create_app(settings)
    router = APIRouter()

    @router.get("/boom-app")
    async def boom_app() -> dict:
        raise AppException("Custom failure", error_code="CUSTOM_418", status_code=418, details={"x": 1})

    @router.post("/validate")
    async def validate_body(payload: _SamplePayload) -> dict:
        return {"count": payload.count}

    @router.get("/boom-unexpected")
    async def boom_unexpected() -> dict:
        raise RuntimeError("sensitive internal db_password=secret_value")

    app.include_router(router, prefix="/api/v1")
    return TestClient(app, raise_server_exceptions=False)


def test_app_exception_returns_structured_error() -> None:
    with _build_test_app() as client:
        resp = client.get("/api/v1/boom-app", headers={"X-Request-ID": "req-123"})
    assert resp.status_code == 418
    body = resp.json()
    assert body["success"] is False
    assert body["error_code"] == "CUSTOM_418"
    assert body["message"] == "Custom failure"
    assert body["details"] == {"x": 1}
    assert body["request_id"] == "req-123"


def test_request_validation_error_returns_422_structured_error() -> None:
    with _build_test_app() as client:
        resp = client.post("/api/v1/validate", json={"count": "not-an-int"})
    assert resp.status_code == 422
    body = resp.json()
    assert body["success"] is False
    assert body["error_code"] == "VALIDATION_ERROR"
    assert isinstance(body["details"], list)


def test_http_404_returns_structured_error() -> None:
    with _build_test_app() as client:
        resp = client.get("/api/v1/does-not-exist")
    assert resp.status_code == 404
    body = resp.json()
    assert body["success"] is False
    assert body["error_code"] == "HTTP_404"


def test_unexpected_exception_masks_internal_details_in_production() -> None:
    with _build_test_app(environment="production") as client:
        resp = client.get("/api/v1/boom-unexpected")
    assert resp.status_code == 500
    body = resp.json()
    assert body["success"] is False
    assert body["error_code"] == "INTERNAL_SERVER_ERROR"
    assert body["details"] is None
    assert "secret_value" not in resp.text
