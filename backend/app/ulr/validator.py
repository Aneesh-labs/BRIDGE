"""Validation rules for ULRDocument and ULR objects before persistence."""

from __future__ import annotations

from ..core.exceptions import AppException
from .schema import ULR_SCHEMA_VERSION, ULRDocument


def validate_ulr_document(doc: ULRDocument) -> ULRDocument:
    """Validate schema version, unique IDs, provenance, and relationship integrity."""
    if doc.schema_version != ULR_SCHEMA_VERSION:
        raise AppException(
            f"Unsupported ULR schema version {doc.schema_version!r}.",
            error_code="INVALID_ULR_VERSION",
            status_code=422,
        )
    if not doc.source_id:
        raise AppException(
            "ULRDocument must reference a valid source_id.",
            error_code="INVALID_ULR_PROVENANCE",
            status_code=422,
        )

    all_objects = (
        *doc.concepts,
        *doc.definitions,
        *doc.explanations,
        *doc.equations,
        *doc.examples,
        *doc.questions,
        *doc.answers,
        *doc.tables,
        *doc.diagrams,
    )
    seen_ids: set[str] = set()
    for obj in all_objects:
        if obj.id in seen_ids:
            raise AppException(
                f"Duplicate ULR object ID {obj.id!r}.",
                error_code="DUPLICATE_ULR_ID",
                status_code=422,
            )
        seen_ids.add(obj.id)
        if not obj.source_ref.segment_id or not obj.source_ref.filename:
            raise AppException(
                f"ULR object {obj.id!r} is missing source provenance.",
                error_code="MISSING_ULR_PROVENANCE",
                status_code=422,
            )

    for rel in doc.relationships:
        if rel.id in seen_ids:
            raise AppException(
                f"Duplicate ULR relationship ID {rel.id!r}.",
                error_code="DUPLICATE_ULR_ID",
                status_code=422,
            )
        seen_ids.add(rel.id)
        if rel.source_object_id not in seen_ids or rel.target_object_id not in seen_ids:
            raise AppException(
                f"ULR relationship {rel.id!r} references unknown object ID.",
                error_code="BROKEN_ULR_RELATIONSHIP",
                status_code=422,
            )

    return doc
