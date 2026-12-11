"""Authenticated spaced-revision planning routes."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.session import get_db_session
from ...repositories.domain import LearningArtifactRepository
from ...services.revision_planner import RevisionPlanningService
from ...services.ulr_query import load_user_ulr_documents
from ..deps import get_current_user_id

router = APIRouter(prefix="/revision", tags=["revision"])


class RevisionPlanRequest(BaseModel):
    exam_date: date
    hours_per_day: float = Field(default=1.5, gt=0.0, le=16.0)
    concepts: list[str] | None = None
    priorities: dict[str, int] | None = None


class RevisionTaskResponse(BaseModel):
    scheduled_date: date
    concept: str
    estimated_minutes: int
    rationale: str


class RevisionPlanResponse(BaseModel):
    plan_id: uuid.UUID
    exam_date: date
    hours_per_day: float
    rationale: str
    created_at: datetime
    tasks: list[RevisionTaskResponse]


@router.post("/plan", response_model=RevisionPlanResponse)
async def create_revision_plan(
    payload: RevisionPlanRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> RevisionPlanResponse:
    concepts = [c.strip() for c in (payload.concepts or []) if c.strip()]
    if not concepts:
        ulr_by_source = await load_user_ulr_documents(session, user_id=user_id, limit=25)
        seen: set[str] = set()
        for _sid, (_art, doc) in ulr_by_source.items():
            for c in doc.concepts:
                if c.title and c.title not in seen:
                    seen.add(c.title)
                    concepts.append(c.title)
            for d in doc.definitions:
                if d.term and d.term not in seen:
                    seen.add(d.term)
                    concepts.append(d.term)
        concepts = concepts[:20]

    plan = RevisionPlanningService().build_plan(
        exam_date=payload.exam_date,
        concepts=concepts,
        hours_per_day=payload.hours_per_day,
        priorities=payload.priorities,
    )

    content: dict[str, Any] = {
        "exam_date": plan.exam_date.isoformat(),
        "hours_per_day": plan.hours_per_day,
        "rationale": plan.rationale,
        "tasks": [
            {
                "scheduled_date": t.scheduled_date.isoformat(),
                "concept": t.concept,
                "estimated_minutes": t.estimated_minutes,
                "rationale": t.rationale,
            }
            for t in plan.tasks
        ],
    }

    repo = LearningArtifactRepository(session)
    saved = await repo.create(
        user_id=user_id,
        artifact_type="RevisionPlan",
        content=content,
    )

    return RevisionPlanResponse(
        plan_id=saved.id,
        exam_date=plan.exam_date,
        hours_per_day=plan.hours_per_day,
        rationale=plan.rationale,
        created_at=saved.created_at,
        tasks=[RevisionTaskResponse(**t) for t in content["tasks"]],
    )


@router.get("/plans", response_model=list[RevisionPlanResponse])
async def list_revision_plans(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> list[RevisionPlanResponse]:
    repo = LearningArtifactRepository(session)
    arts = await repo.list_by_owner(user_id=user_id, limit=30)
    plans: list[RevisionPlanResponse] = []
    for art in arts:
        if art.artifact_type != "RevisionPlan" or not isinstance(art.content, dict):
            continue
        c = art.content
        plans.append(
            RevisionPlanResponse(
                plan_id=art.id,
                exam_date=date.fromisoformat(c["exam_date"]),
                hours_per_day=float(c["hours_per_day"]),
                rationale=str(c["rationale"]),
                created_at=art.created_at,
                tasks=[RevisionTaskResponse(**t) for t in c.get("tasks", [])],
            )
        )
    return plans
