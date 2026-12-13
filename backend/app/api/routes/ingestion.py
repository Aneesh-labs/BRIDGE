"""Authenticated material ingestion, ULR inspection, and lifecycle routes."""

from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import Settings
from ...core.exceptions import AppException
from ...db.session import get_db_session
from ...ingestion.service import MaterialIngestionService
from ...repositories.domain import LearningArtifactRepository, SourceRecordRepository
from ...services.local_storage import LocalObjectStorage
from ...services.ulr_query import load_user_ulr_documents, summarize_ulr_document
# from ...storage import create_storage_provider  # Disabled until S3/R2 bucket is configured
from ..deps import get_app_settings, get_current_user_id

router = APIRouter(prefix="/materials", tags=["materials"])


class ULRSummaryResponse(BaseModel):
    concept_count: int
    definition_count: int
    explanation_count: int
    equation_count: int
    example_count: int
    question_count: int
    relationship_count: int
    segment_count: int


class MaterialUploadResponse(BaseModel):
    source_id: uuid.UUID
    artifact_id: uuid.UUID
    original_filename: str
    processing_status: str
    segment_count: int
    warnings: list[str]
    ulr_summary: ULRSummaryResponse | None = None


class MaterialStatusResponse(BaseModel):
    source_id: uuid.UUID
    original_filename: str
    media_type: str
    file_size: int
    processing_status: str
    created_at: datetime
    ulr_summary: ULRSummaryResponse | None = None
    analyzed: bool = False
    question_bank_count: int = 0
    formula_count: int = 0
    concept_count: int = 0


class MaterialULRResponse(BaseModel):
    source_id: uuid.UUID
    original_filename: str
    processing_status: str
    summary: ULRSummaryResponse
    ulr: dict[str, Any]


async def _analysis_stats_by_source(
    session: AsyncSession, *, user_id: uuid.UUID
) -> dict[str, dict[str, int | bool]]:
    arts = await LearningArtifactRepository(session).list_by_owner(user_id=user_id, limit=120)
    stats: dict[str, dict[str, int | bool]] = {}
    for art in arts:
        atype = getattr(art, "artifact_type", None)
        content = getattr(art, "content", None)
        if not isinstance(content, dict):
            continue
        sid = str(content.get("source_id") or "")
        if not sid:
            continue
        entry = stats.setdefault(sid, {"analyzed": False, "q": 0, "f": 0, "c": 0})
        if atype == "MaterialQuizBank":
            entry["analyzed"] = True
            entry["q"] = max(int(entry["q"]), int(content.get("question_count") or len(content.get("questions") or [])))
        elif atype == "MaterialKnowledge":
            entry["analyzed"] = True
            entry["f"] = max(int(entry["f"]), len(content.get("formulas") or []))
            entry["c"] = max(int(entry["c"]), len(content.get("concepts") or []))
    return stats


@router.get("", response_model=list[MaterialStatusResponse])
async def list_materials(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> list[MaterialStatusResponse]:
    repo = SourceRecordRepository(session)
    records = await repo.list_by_owner(user_id=user_id, limit=50)
    ulr_by_source = await load_user_ulr_documents(session, user_id=user_id, limit=100)
    astats = await _analysis_stats_by_source(session, user_id=user_id)

    items: list[MaterialStatusResponse] = []
    for rec in records:
        pair = ulr_by_source.get(str(rec.id))
        summary = (
            ULRSummaryResponse(**summarize_ulr_document(pair[1]).to_dict())
            if pair is not None
            else None
        )
        st = astats.get(str(rec.id), {})
        items.append(
            MaterialStatusResponse(
                source_id=rec.id,
                original_filename=rec.original_filename,
                media_type=rec.media_type,
                file_size=rec.file_size,
                processing_status=rec.processing_status,
                created_at=rec.created_at,
                ulr_summary=summary,
                analyzed=bool(st.get("analyzed", False)),
                question_bank_count=int(st.get("q", 0)),
                formula_count=int(st.get("f", 0)),
                concept_count=int(st.get("c", 0)),
            )
        )
    return items


@router.post("/upload", response_model=MaterialUploadResponse)
async def upload_material(
    file: UploadFile = File(...),
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
) -> MaterialUploadResponse:
    data = await file.read()
    # storage = create_storage_provider(settings)
    storage = LocalObjectStorage(Path(settings.local_storage_dir))
    service = MaterialIngestionService(session=session, storage=storage)
    outcome = await service.ingest(
        user_id=user_id,
        filename=file.filename or "upload.bin",
        content_type=file.content_type or "application/octet-stream",
        data=data,
    )
    summary = ULRSummaryResponse(**summarize_ulr_document(outcome.ulr_document).to_dict())
    return MaterialUploadResponse(
        source_id=outcome.source_record.id,
        artifact_id=outcome.artifact.id,
        original_filename=outcome.source_record.original_filename,
        processing_status=outcome.source_record.processing_status,
        segment_count=len(outcome.segments),
        warnings=list(outcome.warnings),
        ulr_summary=summary,
    )


@router.get("/{source_id}", response_model=MaterialStatusResponse)
async def get_material_status(
    source_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> MaterialStatusResponse:
    repo = SourceRecordRepository(session)
    rec = await repo.get_by_id_and_owner(source_id, user_id=user_id)
    ulr_by_source = await load_user_ulr_documents(session, user_id=user_id, limit=100)
    pair = ulr_by_source.get(str(rec.id))
    summary = (
        ULRSummaryResponse(**summarize_ulr_document(pair[1]).to_dict())
        if pair is not None
        else None
    )
    return MaterialStatusResponse(
        source_id=rec.id,
        original_filename=rec.original_filename,
        media_type=rec.media_type,
        file_size=rec.file_size,
        processing_status=rec.processing_status,
        created_at=rec.created_at,
        ulr_summary=summary,
    )


@router.get("/{source_id}/ulr", response_model=MaterialULRResponse)
async def get_material_ulr(
    source_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> MaterialULRResponse:
    repo = SourceRecordRepository(session)
    rec = await repo.get_by_id_and_owner(source_id, user_id=user_id)
    ulr_by_source = await load_user_ulr_documents(session, user_id=user_id, limit=100)
    pair = ulr_by_source.get(str(rec.id))
    if pair is None:
        raise AppException(
            "ULR representation has not been generated for this material yet.",
            error_code="ULR_NOT_FOUND",
            status_code=404,
        )
    doc = pair[1]
    summary = ULRSummaryResponse(**summarize_ulr_document(doc).to_dict())
    return MaterialULRResponse(
        source_id=rec.id,
        original_filename=rec.original_filename,
        processing_status=rec.processing_status,
        summary=summary,
        ulr=doc.model_dump(mode="json"),
    )


@router.get("/{source_id}/download")
async def download_material(
    source_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
) -> Response:
    repo = SourceRecordRepository(session)
    rec = await repo.get_by_id_and_owner(source_id, user_id=user_id)
    # storage = create_storage_provider(settings)
    storage = LocalObjectStorage(Path(settings.local_storage_dir))
    data = await storage.get_object(key=rec.storage_reference)
    return Response(
        content=data,
        media_type=rec.media_type,
        headers={"Content-Disposition": f'attachment; filename="{rec.original_filename}"'},
    )


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_material(
    source_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
) -> None:
    repo = SourceRecordRepository(session)
    rec = await repo.get_by_id_and_owner(source_id, user_id=user_id)

    ulr_by_source = await load_user_ulr_documents(session, user_id=user_id, limit=100)
    pair = ulr_by_source.get(str(rec.id))
    if pair is not None:
        artifacts_repo = LearningArtifactRepository(session)
        await artifacts_repo.delete_by_owner(pair[0].id, user_id=user_id)

    # storage = create_storage_provider(settings)
    storage = LocalObjectStorage(Path(settings.local_storage_dir))
    try:
        await storage.delete_object(key=rec.storage_reference)
    except Exception:
        pass

    await repo.delete_by_owner(source_id, user_id=user_id)
