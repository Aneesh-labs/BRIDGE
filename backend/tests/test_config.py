"""Tests for configuration loading and validation."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings, load_settings


def test_default_settings_load_cleanly(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for key in list(monkeypatch._setitem) if hasattr(monkeypatch, "_setitem") else []:
        pass
    monkeypatch.delenv("BRIDGE_ENVIRONMENT", raising=False)
    monkeypatch.delenv("BRIDGE_PORT", raising=False)
    settings = load_settings(env_file=tmp_path / "nonexistent.env")
    assert settings.app_name == "BRIDGE Backend"
    assert settings.environment == "development"
    assert settings.api_prefix == "/api/v1"
    assert settings.port == 8000


def test_load_settings_from_env_file_and_env_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "BRIDGE_APP_NAME=FromFile\n"
        "BRIDGE_ENVIRONMENT=testing\n"
        "BRIDGE_PORT=9001\n"
        "BRIDGE_CORS_ORIGINS=http://localhost:3000,http://localhost:5173\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("BRIDGE_APP_NAME", "FromEnvOverride")
    settings = load_settings(env_file=env_file)
    assert settings.app_name == "FromEnvOverride"
    assert settings.environment == "testing"
    assert settings.port == 9001
    assert settings.cors_origins == ["http://localhost:3000", "http://localhost:5173"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"environment": "staging"},
        {"port": 0},
        {"port": 70000},
        {"api_prefix": "api/v1"},
        {"log_level": "TRACE"},
    ],
)
def test_invalid_configuration_is_rejected(kwargs: dict) -> None:
    with pytest.raises((ValidationError, ValueError)):
        Settings(**kwargs)


def test_environment_var_fallback_sets_production(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("BRIDGE_ENVIRONMENT", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/bridge")
    monkeypatch.setenv("BRIDGE_JWT_SECRET_KEY", "prod-secret-key")
    settings = load_settings(env_file=tmp_path / "none.env")
    assert settings.environment == "production"
    assert settings.database_url == "postgresql+asyncpg://u:p@localhost:5432/bridge"
