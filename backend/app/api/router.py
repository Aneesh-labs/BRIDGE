"""Versioned API router registration."""

from __future__ import annotations

from fastapi import APIRouter

from .routes.auth import router as auth_router
from .routes.health import router as health_router
from .routes.ingestion import router as ingestion_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(health_router)
api_router.include_router(ingestion_router)
