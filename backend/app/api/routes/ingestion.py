"""Fail-closed material ingestion API routes (authentication required)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends

from ...core.exceptions import AppException

router = APIRouter(prefix="/materials", tags=["materials"])


def require_authenticated_user() -> uuid.UUID:
    """Fail-closed placeholder until authentication/JWT is implemented."""
    raise AppException(
        "Authentication is required to access material ingestion endpoints.",
        error_code="AUTHENTICATION_REQUIRED",
        status_code=401,
    )


@router.post("/upload")
async def upload_material(
    _user_id: uuid.UUID = Depends(require_authenticated_user),
) -> dict[str, str]:
    return {"status": "unreachable"}


@router.get("/{source_id}")
async def get_material_status(
    source_id: uuid.UUID,
    _user_id: uuid.UUID = Depends(require_authenticated_user),
) -> dict[str, str]:
    return {"source_id": str(source_id)}
