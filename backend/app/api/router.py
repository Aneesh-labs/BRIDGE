"""Versioned API router registration."""

from __future__ import annotations

from fastapi import APIRouter

from .routes.ai_hub import router as ai_hub_router
from .routes.ai_status import router as ai_status_router
from .routes.auth import router as auth_router
from .routes.health import router as health_router
from .routes.ingestion import router as ingestion_router
from .routes.learn import router as learn_router
from .routes.revision import router as revision_router
from .routes.ulr import router as ulr_router

api_router = APIRouter()
api_router.include_router(ai_hub_router)
api_router.include_router(ai_status_router)
api_router.include_router(auth_router)
api_router.include_router(health_router)
api_router.include_router(ingestion_router)
api_router.include_router(learn_router)
api_router.include_router(revision_router)
api_router.include_router(ulr_router)
