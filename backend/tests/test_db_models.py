"""Unit tests for SQLAlchemy 2.x ORM models, constraints, and Alembic metadata."""

from __future__ import annotations

import uuid
from datetime import timezone

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.db.base import Base
from app.db.models import (
    InteractionEvent,
    LearnerProfile,
    LearningArtifact,
    LearningSession,
    LearningTask,
    SourceRecord,
    User,
    _utcnow,
)


def test_all_seven_domain_tables_registered_on_metadata() -> None:
    expected = {
        "users",
        "learner_profiles",
        "learning_sessions",
        "learning_tasks",
        "interaction_events",
        "source_records",
        "learning_artifacts",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))


def test_uuid_and_utc_timestamp_defaults() -> None:
    ts = _utcnow()
    assert ts.tzinfo == timezone.utc
    u = User(id=uuid.uuid4(), email="a@b.com", display_name="Alice")
    assert isinstance(u.id, uuid.UUID)
    assert LearnerProfile.__table__.c.user_id.unique is True
    assert LearningSession.__table__.c.user_id.nullable is False
    assert LearningTask.__table__.c.session_id.nullable is False
    assert InteractionEvent.__table__.c.task_id.nullable is True
    assert SourceRecord.__table__.c.user_id.nullable is False
    assert LearningArtifact.__table__.c.user_id.nullable is False


def test_production_requires_database_url() -> None:
    with pytest.raises(ValidationError, match="DATABASE_URL is required"):
        Settings(environment="production", database_url=None)
