"""Async SQLAlchemy engine, session factory, and lifecycle management."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from ..core.config import Settings
from ..core.exceptions import AppException


logger = logging.getLogger(__name__)

_LIBPQ_SSL_MODE_MAP: dict[str, str | bool] = {
    "disable": False,
    "allow": "allow",
    "prefer": "prefer",
    "require": "require",
    "verify-ca": "verify-ca",
    "verify-full": "verify-full",
}


def prepare_asyncpg_url_and_connect_args(url: str) -> tuple[str, dict[str, Any]]:
    """Strip libpq-only query params (sslmode, channel_binding) and map SSL for asyncpg."""
    parts = urlsplit(url)
    if not parts.query:
        return url, {}

    connect_args: dict[str, Any] = {}
    filtered_params: list[tuple[str, str]] = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        lower_key = key.lower()
        if lower_key == "sslmode":
            mapped = _LIBPQ_SSL_MODE_MAP.get(value.strip().lower())
            if mapped is not None:
                connect_args["ssl"] = mapped
        elif lower_key == "channel_binding":
            # libpq-only parameter; asyncpg.connect() rejects it with TypeError
            continue
        else:
            filtered_params.append((key, value))

    clean_query = urlencode(filtered_params)
    clean_url = urlunsplit((parts.scheme, parts.netloc, parts.path, clean_query, parts.fragment))
    return clean_url, connect_args


class DatabaseManager:
    """Manages the async SQLAlchemy engine and session factory."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.engine: AsyncEngine | None = None
        self.session_factory: async_sessionmaker[AsyncSession] | None = None

        if settings.database_url:
            clean_url, connect_args = prepare_asyncpg_url_and_connect_args(settings.database_url)
            self.engine = create_async_engine(
                clean_url,
                pool_size=settings.db_pool_size,
                max_overflow=settings.db_max_overflow,
                pool_timeout=settings.db_pool_timeout,
                echo=settings.db_echo,
                pool_pre_ping=True,
                connect_args=connect_args,
            )
            self.session_factory = async_sessionmaker(
                bind=self.engine,
                class_=AsyncSession,
                expire_on_commit=False,
                autoflush=False,
            )

    @property
    def is_configured(self) -> bool:
        return self.engine is not None and self.session_factory is not None

    async def check_connection(self) -> tuple[bool, str]:
        """Verify database reachability without exposing credentials."""
        if not self.is_configured or self.engine is None:
            return False, "Database is not configured."
        try:
            async with self.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return True, "ok"
        except Exception as exc:
            logger.exception("Database readiness check failed (%s)", type(exc).__name__)
            return False, f"Database connection failed ({type(exc).__name__})."

    async def dispose(self) -> None:
        if self.engine is not None:
            await self.engine.dispose()


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding an async database session with rollback on error."""
    db_manager: DatabaseManager | None = getattr(request.app.state, "db_manager", None)
    if db_manager is None or not db_manager.is_configured or db_manager.session_factory is None:
        raise AppException(
            "Database is not configured.",
            error_code="DATABASE_NOT_CONFIGURED",
            status_code=503,
        )
    async with db_manager.session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
