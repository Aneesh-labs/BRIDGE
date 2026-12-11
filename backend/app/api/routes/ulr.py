"""Owner-scoped Universal Learning Representation (ULR) knowledge exploration routes."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.session import get_db_session
from ...services.ulr_query import load_user_ulr_documents, summarize_ulr_document
from ..deps import get_current_user_id

router = APIRouter(prefix="/ulr", tags=["ulr"])


class ULRKnowledgeOverviewResponse(BaseModel):
    source_count: int
    total_concepts: int
    total_definitions: int
    total_equations: int
    total_examples: int
    total_questions: int
    concepts: list[dict[str, Any]]
    definitions: list[dict[str, Any]]
    equations: list[dict[str, Any]]
    explanations: list[dict[str, Any]]
    examples: list[dict[str, Any]]
    relationships: list[dict[str, Any]]


def _matches_query(query: str, *fields: str) -> bool:
    if not query:
        return True
    q = query.lower()
    return any(q in f.lower() for f in fields if f)


@router.get("/concepts", response_model=ULRKnowledgeOverviewResponse)
async def list_ulr_knowledge(
    q: str = Query(default="", max_length=200),
    source_id: uuid.UUID | None = Query(default=None),
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> ULRKnowledgeOverviewResponse:
    """Return owner-scoped ULR concepts, definitions, equations, and relationships."""
    ulr_by_source = await load_user_ulr_documents(session, user_id=user_id, limit=100)
    query = q.strip()
    source_filter = str(source_id) if source_id else None

    concepts: list[dict[str, Any]] = []
    definitions: list[dict[str, Any]] = []
    equations: list[dict[str, Any]] = []
    explanations: list[dict[str, Any]] = []
    examples: list[dict[str, Any]] = []
    relationships: list[dict[str, Any]] = []

    total_concepts = 0
    total_definitions = 0
    total_equations = 0
    total_examples = 0
    total_questions = 0
    matched_sources = 0

    for sid, (_art, doc) in ulr_by_source.items():
        if source_filter and sid != source_filter:
            continue
        matched_sources += 1
        summary = summarize_ulr_document(doc)
        total_concepts += summary.concept_count
        total_definitions += summary.definition_count
        total_equations += summary.equation_count
        total_examples += summary.example_count
        total_questions += summary.question_count

        for c in doc.concepts:
            if _matches_query(query, c.title, c.summary):
                concepts.append(c.model_dump(mode="json"))
        for d in doc.definitions:
            if _matches_query(query, d.term, d.statement):
                definitions.append(d.model_dump(mode="json"))
        for eq in doc.equations:
            if _matches_query(query, eq.expression, eq.context):
                equations.append(eq.model_dump(mode="json"))
        for ex in doc.explanations:
            if _matches_query(query, ex.topic, ex.body):
                explanations.append(ex.model_dump(mode="json"))
        for eg in doc.examples:
            if _matches_query(query, eg.title, eg.body):
                examples.append(eg.model_dump(mode="json"))
        for rel in doc.relationships:
            relationships.append(rel.model_dump(mode="json"))

    return ULRKnowledgeOverviewResponse(
        source_count=matched_sources,
        total_concepts=total_concepts,
        total_definitions=total_definitions,
        total_equations=total_equations,
        total_examples=total_examples,
        total_questions=total_questions,
        concepts=concepts[:100],
        definitions=definitions[:100],
        equations=equations[:100],
        explanations=explanations[:100],
        examples=examples[:100],
        relationships=relationships[:200],
    )
