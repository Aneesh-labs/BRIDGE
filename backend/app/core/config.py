"""Application configuration management using Pydantic and environment variables."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import BaseModel, Field, SecretStr, field_validator, model_validator


class Settings(BaseModel):
    """Validated application settings."""

    app_name: str = Field(default="BRIDGE Backend", min_length=1)
    environment: Literal["development", "testing", "production"] = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"
    api_version: str = "0.1.0"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "https://aneeshbridge.vercel.app",
        ]
    )

    # Database configuration (Stage 3, Cycle 2)
    database_url: str | None = None
    db_pool_size: int = Field(default=5, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_timeout: float = Field(default=30.0, gt=0.0)
    db_echo: bool = False

    # Gemini Developer API configuration (Stage 4, Unit 4.1)
    gemini_api_key: SecretStr | None = None
    gemini_default_model: str | None = None
    gemini_timeout_seconds: float = Field(default=30.0, gt=0.0)
    gemini_max_retries: int = Field(default=2, ge=0, le=5)

    # Authentication / JWT configuration
    jwt_secret_key: SecretStr = Field(default=SecretStr("dev-insecure-jwt-secret-change-in-prod"))
    jwt_expire_minutes: int = Field(default=60, ge=5, le=10080)

    # AI Provider & Model Hub (BYOK) configuration
    byok_enabled: bool = False
    ai_encryption_master_key: SecretStr | None = None
    ai_encryption_key_version: int = Field(default=1, ge=1)
    ai_encryption_previous_keys: dict[int, SecretStr] = Field(default_factory=dict)
    ai_catalogue_cache_ttl_seconds: int = Field(default=3600, ge=60, le=86400)
    ai_request_timeout_seconds: float = Field(default=45.0, gt=0.0, le=300.0)
    ai_max_concurrent_requests: int = Field(default=12, ge=1, le=200)

    # Persistent File Storage configuration (Neon PostgreSQL BYTEA in production)
    file_storage_backend: Literal["postgres", "local"] = "postgres"
    max_upload_bytes: int = Field(default=20 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)
    max_user_storage_bytes: int = Field(default=100 * 1024 * 1024, ge=1024, le=10 * 1024 * 1024 * 1024)
    upload_concurrency: int = Field(default=4, ge=1, le=64)
    download_concurrency: int = Field(default=8, ge=1, le=128)
    storage_backend: Literal["local", "s3"] = "local"
    local_storage_dir: str = "local_storage"
    s3_endpoint_url: str | None = None
    s3_bucket: str | None = None
    s3_region: str = "auto"
    s3_access_key_id: SecretStr | None = None
    s3_secret_access_key: SecretStr | None = None
    s3_public_base_url: str | None = None

    # Durable Workflow & Retrieval flags (BRIDGE 3.0 Phases 2 & 6)
    workflow_backend: Literal["inline_async", "render_workflows"] = "inline_async"
    render_api_key: SecretStr | None = None
    render_workflow_slug: str | None = None
    hybrid_retrieval_enabled: bool = False

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, v: str | None) -> str | None:
        if not isinstance(v, str) or not v.strip():
            return v
        url = v.strip()
        if url.startswith("postgres://"):
            return "postgresql+asyncpg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+asyncpg://" + url[len("postgresql://") :]
        return url

    @model_validator(mode="after")
    def _validate_production_database(self) -> "Settings":
        if self.environment == "production" and not self.database_url:
            raise ValueError("DATABASE_URL is required when environment is 'production'.")
        if self.environment == "production" and self.jwt_secret_key.get_secret_value() == "dev-insecure-jwt-secret-change-in-prod":
            raise ValueError("BRIDGE_JWT_SECRET_KEY must be set in production.")
        return self

    @field_validator("api_prefix")
    @classmethod
    def _validate_api_prefix(cls, v: str) -> str:
        if not v.startswith("/"):
            raise ValueError("api_prefix must start with '/'")
        return v.rstrip("/") or "/api/v1"

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, v: str) -> str:
        return v.upper() if isinstance(v, str) else v


def _parse_bool(val: str | None, default: bool) -> bool:
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _parse_cors(val: str | None) -> list[str] | None:
    if val is None or not val.strip():
        return None
    return [item.strip().rstrip("/") for item in val.split(",") if item.strip()]


def load_settings(env_file: Path | str | None = ".env") -> Settings:
    """Load settings from environment variables and an optional .env file."""
    file_vars: dict[str, str] = {}
    if env_file is not None:
        path = Path(env_file)
        if path.is_file():
            raw = dotenv_values(path)
            file_vars = {k: v for k, v in raw.items() if v is not None}

    def get_val(key: str) -> str | None:
        return os.environ.get(key, file_vars.get(key))

    kwargs: dict[str, object] = {}
    if (v := get_val("BRIDGE_APP_NAME")) is not None:
        kwargs["app_name"] = v
    if (v := get_val("BRIDGE_ENVIRONMENT") or get_val("ENVIRONMENT")) is not None:
        kwargs["environment"] = v
    if (v := get_val("BRIDGE_DEBUG")) is not None:
        kwargs["debug"] = _parse_bool(v, False)
    if (v := get_val("BRIDGE_API_PREFIX")) is not None:
        kwargs["api_prefix"] = v
    if (v := get_val("BRIDGE_HOST")) is not None:
        kwargs["host"] = v
    if (v := get_val("BRIDGE_PORT")) is not None:
        kwargs["port"] = int(v)
    if (v := get_val("BRIDGE_LOG_LEVEL")) is not None:
        kwargs["log_level"] = v
    if (cors := _parse_cors(get_val("BRIDGE_CORS_ORIGINS"))) is not None:
        kwargs["cors_origins"] = cors
    if (v := get_val("DATABASE_URL") or get_val("BRIDGE_DATABASE_URL")) is not None:
        kwargs["database_url"] = v
    if (v := get_val("DB_POOL_SIZE")) is not None:
        kwargs["db_pool_size"] = int(v)
    if (v := get_val("DB_MAX_OVERFLOW")) is not None:
        kwargs["db_max_overflow"] = int(v)
    if (v := get_val("DB_POOL_TIMEOUT")) is not None:
        kwargs["db_pool_timeout"] = float(v)
    if (v := get_val("DB_ECHO")) is not None:
        kwargs["db_echo"] = _parse_bool(v, False)
    if (v := get_val("GEMINI_API_KEY")) is not None and v.strip():
        kwargs["gemini_api_key"] = SecretStr(v.strip())
    if (v := get_val("GEMINI_DEFAULT_MODEL")) is not None and v.strip():
        kwargs["gemini_default_model"] = v.strip()
    if (v := get_val("GEMINI_TIMEOUT_SECONDS")) is not None:
        kwargs["gemini_timeout_seconds"] = float(v)
    if (v := get_val("GEMINI_MAX_RETRIES")) is not None:
        kwargs["gemini_max_retries"] = int(v)
    if (v := get_val("BRIDGE_JWT_SECRET_KEY")) is not None and v.strip():
        kwargs["jwt_secret_key"] = SecretStr(v.strip())
    if (v := get_val("BRIDGE_JWT_EXPIRE_MINUTES")) is not None:
        kwargs["jwt_expire_minutes"] = int(v)
    if (v := get_val("BRIDGE_BYOK_ENABLED")) is not None:
        kwargs["byok_enabled"] = _parse_bool(v, False)
    if (v := get_val("BRIDGE_AI_ENCRYPTION_MASTER_KEY")) is not None and v.strip():
        kwargs["ai_encryption_master_key"] = SecretStr(v.strip())
    if (v := get_val("BRIDGE_AI_ENCRYPTION_KEY_VERSION")) is not None:
        kwargs["ai_encryption_key_version"] = int(v)
    if (v := get_val("BRIDGE_AI_CATALOGUE_CACHE_TTL_SECONDS")) is not None:
        kwargs["ai_catalogue_cache_ttl_seconds"] = int(v)
    if (v := get_val("BRIDGE_AI_REQUEST_TIMEOUT_SECONDS")) is not None:
        kwargs["ai_request_timeout_seconds"] = float(v)
    if (v := get_val("BRIDGE_AI_MAX_CONCURRENT_REQUESTS")) is not None:
        kwargs["ai_max_concurrent_requests"] = int(v)
    if (v := get_val("BRIDGE_FILE_STORAGE_BACKEND")) is not None and v.strip():
        kwargs["file_storage_backend"] = v.strip().lower()
    elif (kwargs.get("environment") or "development") != "production":
        # Default to postgres when explicitly requested, or local in dev/test when no async session is passed
        kwargs.setdefault("file_storage_backend", "local")
    if (v := get_val("BRIDGE_MAX_UPLOAD_BYTES")) is not None and v.strip():
        kwargs["max_upload_bytes"] = int(v)
    if (v := get_val("BRIDGE_MAX_USER_STORAGE_BYTES")) is not None and v.strip():
        kwargs["max_user_storage_bytes"] = int(v)
    if (v := get_val("BRIDGE_UPLOAD_CONCURRENCY")) is not None and v.strip():
        kwargs["upload_concurrency"] = int(v)
    if (v := get_val("BRIDGE_DOWNLOAD_CONCURRENCY")) is not None and v.strip():
        kwargs["download_concurrency"] = int(v)
    if (v := get_val("STORAGE_BACKEND")) is not None and v.strip():
        kwargs["storage_backend"] = v.strip().lower()
    if (v := get_val("LOCAL_STORAGE_DIR")) is not None and v.strip():
        kwargs["local_storage_dir"] = v.strip()
    if (v := get_val("S3_ENDPOINT_URL")) is not None and v.strip():
        kwargs["s3_endpoint_url"] = v.strip()
    if (v := get_val("S3_BUCKET")) is not None and v.strip():
        kwargs["s3_bucket"] = v.strip()
    if (v := get_val("S3_REGION")) is not None and v.strip():
        kwargs["s3_region"] = v.strip()
    if (v := get_val("S3_ACCESS_KEY_ID")) is not None and v.strip():
        kwargs["s3_access_key_id"] = SecretStr(v.strip())
    if (v := get_val("S3_SECRET_ACCESS_KEY")) is not None and v.strip():
        kwargs["s3_secret_access_key"] = SecretStr(v.strip())
    if (v := get_val("S3_PUBLIC_BASE_URL")) is not None and v.strip():
        kwargs["s3_public_base_url"] = v.strip()
    if (v := get_val("WORKFLOW_BACKEND")) is not None and v.strip():
        kwargs["workflow_backend"] = v.strip().lower()
    if (v := get_val("RENDER_API_KEY")) is not None and v.strip():
        kwargs["render_api_key"] = SecretStr(v.strip())
    if (v := get_val("RENDER_WORKFLOW_SLUG")) is not None and v.strip():
        kwargs["render_workflow_slug"] = v.strip()
    if (v := get_val("BRIDGE_HYBRID_RETRIEVAL_ENABLED")) is not None:
        kwargs["hybrid_retrieval_enabled"] = _parse_bool(v, False)

    return Settings(**kwargs)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return load_settings()
