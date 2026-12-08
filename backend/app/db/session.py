"""Async SQLAlchemy engine, session factory, and lifecycle management."""

from __future__ import annotations

from collections.abc import AsyncIterator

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


class DatabaseManager:
    """Manages the async SQLAlchemy engine and session factory."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.engine: AsyncEngine | None = None
        self.session_factory: async_sessionmaker[AsyncSession] | None = None

        if settings.database_url:
            self.engine = create_async_engine(
                settings.database_url,
                pool_size=settings.db_pool_size,
                max_overflow=settings.db_max_overflow,
                pool_timeout=settings.db_pool_timeout,
                echo=settings.db_echo,
                pool_pre_ping=True,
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
