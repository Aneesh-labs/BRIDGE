"""Non-destructive MaterialQuizBank versioning repository."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from app.repositories.domain import LearningArtifactRepository


@dataclass(frozen=True)
class QuestionBankSummary:
    artifact_id: str
    source_id: str
    bank_version: int
    engine_version: str | None
    subject_domain: str
    question_count: int
    difficulty_distribution: dict[str, int] = field(default_factory=dict)
    insufficient_valid_count: bool = False
    shortfall_reason: str = ""
    average_quality_score: float = 0.0


class QuestionBankRepository:
    """Reads and versions MaterialQuizBank LearningArtifacts without overwriting historical banks."""

    def __init__(self, artifacts_repo: LearningArtifactRepository) -> None:
        self._artifacts = artifacts_repo

    async def list_versions(
        self,
        *,
        user_id: uuid.UUID,
        source_id: uuid.UUID,
        limit: int = 120,
    ) -> list[Any]:
        arts = await self._artifacts.list_by_owner(user_id=user_id, limit=limit)
        sid = str(source_id)
        matches = [
            a
            for a in arts
            if getattr(a, "artifact_type", None) == "MaterialQuizBank"
            and isinstance(getattr(a, "content", None), dict)
            and str(a.content.get("source_id") or "") == sid
        ]
        matches.sort(key=lambda a: int((a.content or {}).get("bank_version") or 1))
        return matches

    async def next_version(self, *, user_id: uuid.UUID, source_id: uuid.UUID) -> int:
        versions = await self.list_versions(user_id=user_id, source_id=source_id)
        if not versions:
            return 1
        return max(int((v.content or {}).get("bank_version") or 1) for v in versions) + 1

    async def latest_summary(
        self,
        *,
        user_id: uuid.UUID,
        source_id: uuid.UUID,
    ) -> QuestionBankSummary | None:
        versions = await self.list_versions(user_id=user_id, source_id=source_id)
        if not versions:
            return None
        latest = versions[-1]
        c = latest.content or {}
        return QuestionBankSummary(
            artifact_id=str(latest.id),
            source_id=str(source_id),
            bank_version=int(c.get("bank_version") or 1),
            engine_version=c.get("engine_version"),
            subject_domain=str(c.get("subject_domain") or "general"),
            question_count=int(c.get("question_count") or len(c.get("questions") or [])),
            difficulty_distribution=dict(c.get("difficulty_distribution") or {}),
            insufficient_valid_count=bool(c.get("insufficient_valid_count", False)),
            shortfall_reason=str(c.get("shortfall_reason") or ""),
            average_quality_score=float(c.get("average_quality_score") or 0.0),
        )
