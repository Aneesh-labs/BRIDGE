"""Deterministic revision-planning service."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from ..core.exceptions import AppException


@dataclass(frozen=True)
class RevisionTaskItem:
    scheduled_date: date
    concept: str
    estimated_minutes: int
    rationale: str


@dataclass(frozen=True)
class RevisionPlanResult:
    exam_date: date
    hours_per_day: float
    tasks: tuple[RevisionTaskItem, ...]
    rationale: str


class RevisionPlanningService:
    """Generates deterministic revision schedules without inventing learner data."""

    def build_plan(
        self,
        *,
        exam_date: date,
        concepts: list[str],
        hours_per_day: float,
        priorities: dict[str, int] | None = None,
        start_date: date | None = None,
    ) -> RevisionPlanResult:
        today = start_date or date.today()
        if exam_date <= today:
            raise AppException(
                "Exam date must be in the future.",
                error_code="INVALID_REVISION_SCHEDULE",
                status_code=422,
            )
        if hours_per_day <= 0 or hours_per_day > 16.0:
            raise AppException(
                "hours_per_day must be > 0 and <= 16.",
                error_code="INVALID_REVISION_SCHEDULE",
                status_code=422,
            )
        if not concepts:
            raise AppException(
                "At least one concept is required to build a revision plan.",
                error_code="INVALID_REVISION_SCHEDULE",
                status_code=422,
            )

        prio = priorities or {}
        ordered = sorted(concepts, key=lambda c: (-prio.get(c, 0), c))
        days_available = (exam_date - today).days
        mins_per_day = int(hours_per_day * 60)

        tasks: list[RevisionTaskItem] = []
        for idx, concept in enumerate(ordered):
            day_offset = idx % days_available
            sched_date = today + timedelta(days=day_offset)
            p_val = prio.get(concept, 0)
            tasks.append(
                RevisionTaskItem(
                    scheduled_date=sched_date,
                    concept=concept,
                    estimated_minutes=min(mins_per_day, 60),
                    rationale=f"Scheduled for {sched_date.isoformat()} (priority={p_val}).",
                )
            )

        return RevisionPlanResult(
            exam_date=exam_date,
            hours_per_day=hours_per_day,
            tasks=tuple(tasks),
            rationale=f"Distributed {len(ordered)} concept(s) across {days_available} day(s) at {hours_per_day}h/day.",
        )
