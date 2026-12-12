"""Owner-scoped Knowledge Library & Concept Exploration routes (powered by Gemini Analyse Notes)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.session import get_db_session
from ...repositories.domain import LearningArtifactRepository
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
    summaries: list[dict[str, Any]]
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
    """Return owner-scoped Gemini-curated formulas, definitions, concepts, and summaries."""
    repo = LearningArtifactRepository(session)
    artifacts = await repo.list_by_owner(user_id=user_id, limit=120)
    query = q.strip()
    source_filter = str(source_id) if source_id else None

    concepts: list[dict[str, Any]] = []
    definitions: list[dict[str, Any]] = []
    equations: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []
    relationships: list[dict[str, Any]] = []
    seen_sources: set[str] = set()
    seen_knowledge_sources: set[str] = set()
    seen_summary_sources: set[str] = set()
    total_questions = 0
    seen_quiz_sources: set[str] = set()

    for art in artifacts:
        atype = getattr(art, "artifact_type", None)
        content = getattr(art, "content", None)
        if not isinstance(content, dict):
            continue
        sid = str(content.get("source_id") or "")
        if source_filter and sid != source_filter:
            continue

        if atype == "MaterialQuizBank" and sid and sid not in seen_quiz_sources:
            seen_quiz_sources.add(sid)
            total_questions += int(content.get("question_count") or len(content.get("questions") or []))

        elif atype == "MaterialSummary" and sid and sid not in seen_summary_sources:
            seen_summary_sources.add(sid)
            seen_sources.add(sid)
            summaries.append(
                {
                    "source_id": sid,
                    "filename": str(content.get("filename") or ""),
                    "title": str(content.get("title") or ""),
                    "central_idea": str(content.get("central_idea") or ""),
                    "chapter_overview": str(content.get("chapter_overview") or ""),
                    "key_takeaways": list(content.get("key_takeaways") or []),
                    "exam_highlights": list(content.get("exam_highlights") or []),
                }
            )

        elif atype == "MaterialKnowledge" and sid and sid not in seen_knowledge_sources:
            seen_knowledge_sources.add(sid)
            seen_sources.add(sid)
            fname = str(content.get("filename") or "Material")

            for idx, f in enumerate(content.get("formulas") or []):
                if not isinstance(f, dict):
                    continue
                name = str(f.get("name") or "Formula")
                latex = str(f.get("latex") or "").strip().strip("$").strip()
                ctx = str(f.get("context") or "")
                if latex and _matches_query(query, name, latex, ctx):
                    equations.append(
                        {
                            "id": f"eq_{sid}_{idx}",
                            "name": name,
                            "expression": latex,
                            "variables": list(f.get("variables") or []),
                            "context": ctx,
                            "source_ref": {"filename": fname, "source_id": sid, "ref": f.get("source_ref", fname)},
                        }
                    )

            for idx, d in enumerate(content.get("definitions") or []):
                if not isinstance(d, dict):
                    continue
                term = str(d.get("term") or "")
                stmt = str(d.get("statement") or "")
                if term and _matches_query(query, term, stmt):
                    definitions.append(
                        {
                            "id": f"def_{sid}_{idx}",
                            "term": term,
                            "statement": stmt,
                            "source_ref": {"filename": fname, "source_id": sid, "ref": d.get("source_ref", fname)},
                        }
                    )

            for idx, c in enumerate(content.get("concepts") or []):
                if not isinstance(c, dict):
                    continue
                title = str(c.get("title") or "")
                summary = str(c.get("summary") or "")
                if title and _matches_query(query, title, summary):
                    cid = f"con_{sid}_{idx}"
                    concepts.append(
                        {
                            "id": cid,
                            "title": title,
                            "summary": summary,
                            "prerequisites": list(c.get("prerequisites") or []),
                            "related_to": list(c.get("related_to") or []),
                            "source_ref": {"filename": fname, "source_id": sid, "ref": c.get("source_ref", fname)},
                        }
                    )

    return ULRKnowledgeOverviewResponse(
        source_count=len(seen_sources),
        total_concepts=len(concepts),
        total_definitions=len(definitions),
        total_equations=len(equations),
        total_examples=0,
        total_questions=total_questions,
        concepts=concepts[:100],
        definitions=definitions[:100],
        equations=equations[:100],
        summaries=summaries[:50],
        explanations=[],
        examples=[],
        relationships=relationships,
    )
