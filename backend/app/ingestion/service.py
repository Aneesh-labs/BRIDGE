"""Material ingestion orchestration service (Layers A -> B)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import LearningArtifact, SourceRecord
from ..repositories.domain import LearningArtifactRepository, SourceRecordRepository
from ..services.storage_service import ObjectStorageInterface
from ..ulr.builder import build_ulr_from_segments
from ..ulr.schema import ULRDocument
from ..ulr.validator import validate_ulr_document
from .extractors import OCRAdapter, get_extractor_for_extension
from .segmentation import Segment, segment_blocks
from .validation import DEFAULT_MAX_UPLOAD_BYTES, validate_upload


@dataclass(frozen=True)
class IngestionOutcome:
    source_record: SourceRecord
    artifact: LearningArtifact
    ulr_document: ULRDocument
    segments: tuple[Segment, ...]
    warnings: tuple[str, ...]


class MaterialIngestionService:
    """Orchestrates file validation, original preservation, extraction, segmentation, ULR, and persistence."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        storage: ObjectStorageInterface,
        ocr_adapter: OCRAdapter | None = None,
        max_upload_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
    ) -> None:
        self._session = session
        self._storage = storage
        self._ocr = ocr_adapter
        self._max_bytes = max_upload_bytes
        self._sources = SourceRecordRepository(session)
        self._artifacts = LearningArtifactRepository(session)

    async def ingest(
        self,
        *,
        user_id: uuid.UUID,
        filename: str,
        content_type: str,
        data: bytes,
    ) -> IngestionOutcome:
        validated = validate_upload(
            filename=filename,
            content_type=content_type,
            data=data,
            user_id=user_id,
            max_bytes=self._max_bytes,
        )

        # Preserve original file bytes first; clean up if SourceRecord persistence fails
        storage_ref = await self._storage.put_object(
            key=validated.storage_key,
            data=data,
            content_type=validated.media_type,
        )
        try:
            source_rec = await self._sources.create(
                user_id=user_id,
                original_filename=validated.original_filename,
                media_type=validated.media_type,
                file_size=validated.file_size,
                checksum=validated.checksum,
                storage_reference=validated.storage_key,
                metadata={
                    "extension": validated.extension,
                    "storage_provider": storage_ref.provider,
                    "document_version": 1,
                },
            )
        except Exception:
            await self._storage.delete_object(key=validated.storage_key)
            raise

        source_rec.processing_status = "processing"
        await self._session.flush()

        try:
            extractor = get_extractor_for_extension(validated.extension, ocr_adapter=self._ocr)
            extraction = extractor.extract(data, filename=validated.original_filename)
            segments = segment_blocks(
                extraction.blocks,
                source_id=str(source_rec.id),
                filename=validated.original_filename,
            )
            ulr_doc = build_ulr_from_segments(
                segments,
                source_id=str(source_rec.id),
                extraction_method=extraction.extractor_name,
            )
            validate_ulr_document(ulr_doc)

            artifact = await self._artifacts.create(
                user_id=user_id,
                artifact_type="ULRDocument",
                content=ulr_doc.model_dump(mode="json"),
                source_references=[
                    {
                        "source_id": str(source_rec.id),
                        "filename": validated.original_filename,
                        "checksum": validated.checksum,
                    }
                ],
            )
            source_rec.processing_status = "completed"
            await self._session.flush()
            return IngestionOutcome(
                source_record=source_rec,
                artifact=artifact,
                ulr_document=ulr_doc,
                segments=segments,
                warnings=extraction.warnings,
            )
        except Exception:
            source_rec.processing_status = "failed"
            await self._session.flush()
            raise
