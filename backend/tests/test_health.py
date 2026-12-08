"""Tests for FastAPI application startup, lifecycle, and /api/v1/health."""

from __future__ import annotations

from datetime import datetime

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_health_endpoint_returns_200_and_valid_schema() -> None:
    settings = Settings(
        app_name="BRIDGE Test",
        environment="testing",
        api_version="0.1.0",
        log_level="WARNING",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        resp = client.get("/api/v1/health")

    assert resp.status_code == 200
    assert "X-Request-ID" in resp.headers
    body = resp.json()
    assert body["status"] == "ok"
    assert body["app_name"] == "BRIDGE Test"
    assert body["environment"] == "testing"
    assert body["api_version"] == "0.1.0"
    # Valid ISO-8601 UTC timestamp
    parsed_ts = datetime.fromisoformat(body["timestamp"].replace("Z", "+00:00"))
    assert parsed_ts.tzinfo is not None


def test_custom_api_prefix_routing() -> None:
    settings = Settings(environment="testing", api_prefix="/api/v2")
    app = create_app(settings)
    with TestClient(app) as client:
        assert client.get("/api/v2/health").status_code == 200
        assert client.get("/api/v1/health").status_code == 404
