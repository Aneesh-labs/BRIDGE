"""FastAPI application factory and lifecycle management."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.router import api_router
from .core.config import Settings, get_settings
from .core.exceptions import register_exception_handlers
from .core.logging import configure_logging
from .db.session import DatabaseManager
from .middleware.request_id import RequestIDMiddleware


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    logger = configure_logging(settings)
    logger.info("Starting %s (env=%s)", settings.app_name, settings.environment)
    yield
    db_manager: DatabaseManager | None = getattr(app.state, "db_manager", None)
    if db_manager is not None:
        await db_manager.dispose()
    logger.info("Shutting down %s", settings.app_name)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure a FastAPI application instance."""
    resolved = settings or get_settings()

    app = FastAPI(
        title=resolved.app_name,
        version=resolved.api_version,
        debug=resolved.debug,
        lifespan=_lifespan,
    )
    app.state.settings = resolved
    app.state.db_manager = DatabaseManager(resolved)

    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

    register_exception_handlers(app, environment=resolved.environment)
    app.include_router(api_router, prefix=resolved.api_prefix)

    @app.get("/")
    async def root() -> dict[str, str]:
        return {
            "service": resolved.app_name,
            "status": "ok",
            "health": f"{resolved.api_prefix}/health",
        }

    return app


app = create_app()
