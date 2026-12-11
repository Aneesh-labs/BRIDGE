"""Owner-scoped ULR loading, summary calculation, and search helpers."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..repositories.domain import LearningArtifactRepository
from ..ulr.schema import ULRDocument


@dataclass(frozen=True)
class ULRSummary:
    concept_count: int
    definition_count: int
    explanation_count: int
    equation_count: int
    example_count: int
    question_count: int
    relationship_count: int
    segment_count: int

    def to_dict(self) -> dict[str, int]:
        return {
            "concept_count": self.concept_count,
            "definition_count": self.definition_count,
            "explanation_count": self.explanation_count,
            "equation_count": self.equation_count,
            "example_count": self.example_count,
            "question_count": self.question_count,
            "relationship_count": self.relationship_count,
            "segment_count": self.segment_count,
        }


def summarize_ulr_document(doc: ULRDocument) -> ULRSummary:
    segment_ids: set[str] = set()
    for collection in (
        doc.concepts,
        doc.definitions,
        doc.explanations,
        doc.equations,
        doc.examples,
        doc.questions,
        doc.answers,
        doc.tables,
        doc.diagrams,
    ):
        for obj in collection:
            segment_ids.add(obj.source_ref.segment_id)

    return ULRSummary(
        concept_count=len(doc.concepts),
        definition_count=len(doc.definitions),
        explanation_count=len(doc.explanations),
        equation_count=len(doc.equations),
        example_count=len(doc.examples),
        question_count=len(doc.questions),
        relationship_count=len(doc.relationships),
        segment_count=len(segment_ids),
    )


def _extract_source_id(artifact: Any) -> str | None:
    for ref in getattr(artifact, "source_references", None) or ():
        if isinstance(ref, dict) and ref.get("source_id"):
            return str(ref["source_id"])
    content = getattr(artifact, "content", None)
    if isinstance(content, dict) and content.get("source_id"):
        return str(content["source_id"])
    return None


async def load_user_ulr_documents(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    limit: int = 100,
) -> dict[str, tuple[Any, ULRDocument]]:
    """Load owner-scoped ULRDocument artifacts keyed by source_id string."""
    repo = LearningArtifactRepository(session)
    artifacts = await repo.list_by_owner(user_id=user_id, limit=limit)
    by_source: dict[str, tuple[Any, ULRDocument]] = {}

    for art in artifacts:
        if getattr(art, "artifact_type", None) != "ULRDocument":
            continue
        source_id = _extract_source_id(art)
        if not source_id or source_id in by_source:
            continue
        try:
            doc = ULRDocument.model_validate(art.content)
        except Exception:
            continue
        by_source[source_id] = (art, doc)

    return by_source
