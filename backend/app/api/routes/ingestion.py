"""Authenticated material ingestion and status routes."""

from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.session import get_db_session
from ...ingestion.service import MaterialIngestionService
from ...repositories.domain import SourceRecordRepository
from ...services.local_storage import LocalObjectStorage
from ..deps import get_current_user_id

router = APIRouter(prefix="/materials", tags=["materials"])


class MaterialUploadResponse(BaseModel):
    source_id: uuid.UUID
    artifact_id: uuid.UUID
    original_filename: str
    processing_status: str
    segment_count: int
    warnings: list[str]


class MaterialStatusResponse(BaseModel):
    source_id: uuid.UUID
    original_filename: str
    media_type: str
    file_size: int
    processing_status: str
    created_at: datetime


@router.get("", response_model=list[MaterialStatusResponse])
async def list_materials(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> list[MaterialStatusResponse]:
    repo = SourceRecordRepository(session)
    records = await repo.list_by_owner(user_id=user_id, limit=50)
    return [
        MaterialStatusResponse(
            source_id=rec.id,
            original_filename=rec.original_filename,
            media_type=rec.media_type,
            file_size=rec.file_size,
            processing_status=rec.processing_status,
            created_at=rec.created_at,
        )
        for rec in records
    ]


@router.post("/upload", response_model=MaterialUploadResponse)
async def upload_material(
    file: UploadFile = File(...),
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> MaterialUploadResponse:
    data = await file.read()
    storage = LocalObjectStorage(Path("local_storage"))
    service = MaterialIngestionService(session=session, storage=storage)
    outcome = await service.ingest(
        user_id=user_id,
        filename=file.filename or "upload.bin",
        content_type=file.content_type or "application/octet-stream",
        data=data,
    )
    return MaterialUploadResponse(
        source_id=outcome.source_record.id,
        artifact_id=outcome.artifact.id,
        original_filename=outcome.source_record.original_filename,
        processing_status=outcome.source_record.processing_status,
        segment_count=len(outcome.segments),
        warnings=list(outcome.warnings),
    )


@router.get("/{source_id}", response_model=MaterialStatusResponse)
async def get_material_status(
    source_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> MaterialStatusResponse:
    repo = SourceRecordRepository(session)
    rec = await repo.get_by_id_and_owner(source_id, user_id=user_id)
    return MaterialStatusResponse(
        source_id=rec.id,
        original_filename=rec.original_filename,
        media_type=rec.media_type,
        file_size=rec.file_size,
        processing_status=rec.processing_status,
        created_at=rec.created_at,
    )
