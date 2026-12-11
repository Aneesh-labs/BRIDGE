"""Regression tests for production CORS configuration."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app

PROD_ORIGIN = "https://aneeshbridge.vercel.app"
UNAPPROVED_ORIGIN = "https://evil.example.com"


def _make_prod_client() -> TestClient:
    settings = Settings(
        environment="production",
        database_url="postgresql://user:pass@localhost:5432/bridge",
        jwt_secret_key="test-prod-jwt-secret-value-at-least-32-chars",
    )
    return TestClient(create_app(settings))


def test_cors_allows_production_frontend_origin() -> None:
    client = _make_prod_client()
    response = client.get("/api/v1/health", headers={"Origin": PROD_ORIGIN})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == PROD_ORIGIN


def test_cors_options_preflight_succeeds_for_production_origin() -> None:
    client = _make_prod_client()
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": PROD_ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Content-Type,Authorization",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == PROD_ORIGIN
    assert "GET" in (response.headers.get("access-control-allow-methods") or "")


def test_cors_blocks_unapproved_origin() -> None:
    client = _make_prod_client()
    response = client.get("/api/v1/health", headers={"Origin": UNAPPROVED_ORIGIN})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") is None


def test_cors_headers_present_on_500_internal_error() -> None:
    from app.db.session import get_db_session

    settings = Settings(
        environment="production",
        database_url="postgresql://user:pass@localhost:5432/bridge",
        jwt_secret_key="test-prod-jwt-secret-value-at-least-32-chars",
    )
    app = create_app(settings)

    def _boom():
        raise RuntimeError("simulated db outage")

    app.dependency_overrides[get_db_session] = _boom
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "student@bridge.edu", "password": "Password123!"},
        headers={"Origin": PROD_ORIGIN},
    )
    assert response.status_code == 500
    assert response.headers.get("access-control-allow-origin") == PROD_ORIGIN
    assert response.json()["error_code"] == "INTERNAL_SERVER_ERROR"
