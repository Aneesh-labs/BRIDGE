"""Unit 9 tests for non-destructive bank versioning and MaterialStatusResponse metadata."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.assessment.repositories import QuestionBankRepository


class _FakeArtifactRepo:
    def __init__(self, items: list[SimpleNamespace]) -> None:
        self._items = items

    async def list_by_owner(self, *, user_id: uuid.UUID, limit: int = 120, offset: int = 0) -> list[SimpleNamespace]:
        return [a for a in self._items if a.user_id == user_id][:limit]


@pytest.mark.anyio
async def test_question_bank_repository_preserves_versions_and_computes_next() -> None:
    uid = uuid.uuid4()
    sid = uuid.uuid4()
    now = datetime.now(timezone.utc)
    repo_inner = _FakeArtifactRepo(
        [
            SimpleNamespace(
                id=uuid.uuid4(),
                user_id=uid,
                artifact_type="MaterialQuizBank",
                content={
                    "source_id": str(sid),
                    "bank_version": 1,
                    "engine_version": "0.9.0",
                    "question_count": 48,
                    "questions": [],
                },
                created_at=now,
            ),
            SimpleNamespace(
                id=uuid.uuid4(),
                user_id=uid,
                artifact_type="MaterialQuizBank",
                content={
                    "source_id": str(sid),
                    "bank_version": 2,
                    "engine_version": "1.0.0",
                    "subject_domain": "chemistry",
                    "question_count": 50,
                    "difficulty_distribution": {"medium": 20, "hard": 20, "very_challenging": 10},
                    "insufficient_valid_count": False,
                    "average_quality_score": 91.4,
                    "questions": [],
                },
                created_at=now,
            ),
        ]
    )
    qrepo = QuestionBankRepository(repo_inner)  # type: ignore[arg-type]
    versions = await qrepo.list_versions(user_id=uid, source_id=sid)
    assert len(versions) == 2
    assert await qrepo.next_version(user_id=uid, source_id=sid) == 3

    latest = await qrepo.latest_summary(user_id=uid, source_id=sid)
    assert latest is not None
    assert latest.bank_version == 2
    assert latest.engine_version == "1.0.0"
    assert latest.question_count == 50
    assert latest.difficulty_distribution["hard"] == 20
