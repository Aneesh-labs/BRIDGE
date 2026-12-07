"""Pydantic models for BLOL artifacts, sessions, tasks, events, and source contexts."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class SourceReference(BaseModel):
    model_config = ConfigDict(frozen=True)

    material_id: str
    title: str | None = None
    pages: tuple[int, int] | None = None
    excerpt: str = ""


class SourceContext(BaseModel):
    model_config = ConfigDict(frozen=True)

    user_id: str
    sources: tuple[SourceReference, ...] = ()
    untrusted_data_fenced: bool = True


class ArtifactHandle(BaseModel):
    """Reference/handle to a persisted artifact — strictly distinct from concrete artifacts."""

    model_config = ConfigDict(frozen=True)

    artifact_id: str
    artifact_type: str
    owner_user_id: str
    schema_version: str = "1.0.0"


class BaseArtifact(BaseModel):
    model_config = ConfigDict(frozen=True)

    artifact_id: str = Field(default_factory=lambda: _new_id("art"))
    artifact_type: str
    owner_user_id: str
    session_id: str
    task_id: str
    blol_version: str = "0.1"
    schema_version: str = "1.0.0"
    source_refs: tuple[SourceReference, ...] = ()
    created_at: datetime = Field(default_factory=_utcnow)

    def to_handle(self) -> ArtifactHandle:
        return ArtifactHandle(
            artifact_id=self.artifact_id,
            artifact_type=self.artifact_type,
            owner_user_id=self.owner_user_id,
            schema_version=self.schema_version,
        )


class ExplanationArtifact(BaseArtifact):
    artifact_type: Literal["ExplanationArtifact"] = "ExplanationArtifact"
    topic: str
    style: str
    depth: str
    summary: str
    sections: tuple[str, ...]
    included_elements: tuple[str, ...] = ()
    grounded: bool = False


class DefinitionArtifact(BaseArtifact):
    artifact_type: Literal["DefinitionArtifact"] = "DefinitionArtifact"
    term: str
    formal: bool
    definition: str
    prerequisites: tuple[str, ...] = ()
    examples: tuple[str, ...] = ()


class QuizQuestion(BaseModel):
    model_config = ConfigDict(frozen=True)

    question_id: str
    question_type: Literal["mcq", "short_answer", "numerical", "true_false"]
    prompt: str
    options: tuple[str, ...] = ()
    correct_answer: str
    explanation: str = ""


class QuizArtifact(BaseArtifact):
    artifact_type: Literal["QuizArtifact"] = "QuizArtifact"
    source_label: str
    difficulty: str
    questions: tuple[QuizQuestion, ...]


class ModelInvocation(BaseModel):
    model_config = ConfigDict(frozen=True)

    invocation_id: str = Field(default_factory=lambda: _new_id("inv"))
    provider: str
    model_id: str
    capabilities_used: tuple[str, ...]
    latency_ms: float = 0.0
    status: Literal["success", "error", "timeout"] = "success"
    created_at: datetime = Field(default_factory=_utcnow)


class LearningSession(BaseModel):
    model_config = ConfigDict(frozen=True)

    session_id: str = Field(default_factory=lambda: _new_id("sess"))
    user_id: str
    status: Literal["active", "closed"] = "active"
    created_at: datetime = Field(default_factory=_utcnow)
    closed_at: datetime | None = None


class LearningTask(BaseModel):
    model_config = ConfigDict(frozen=True)

    task_id: str = Field(default_factory=lambda: _new_id("task"))
    session_id: str
    user_id: str
    plan_id: str
    blol_source_hash: str
    status: Literal["pending", "running", "completed", "failed", "cancelled"] = "pending"
    created_at: datetime = Field(default_factory=_utcnow)


VALID_TASK_TRANSITIONS: dict[str, frozenset[str]] = {
    "pending": frozenset({"running", "failed", "cancelled"}),
    "running": frozenset({"completed", "failed", "cancelled"}),
    "completed": frozenset(),
    "failed": frozenset(),
    "cancelled": frozenset(),
}


class InteractionEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    event_id: str = Field(default_factory=lambda: _new_id("evt"))
    user_id: str
    session_id: str
    task_id: str
    event_type: Literal[
        "operation_started",
        "operation_completed",
        "operation_failed",
        "artifact_created",
    ]
    operation: str
    source_refs: tuple[str, ...] = ()
    input_refs: tuple[str, ...] = ()
    output_ref: str | None = None
    model_invocation_id: str | None = None
    validation_state: Literal["valid", "invalid", "not_run"] = "valid"
    execution_state: Literal["started", "succeeded", "failed"] = "succeeded"
    correlation_id: str = ""
    timestamp: datetime = Field(default_factory=_utcnow)


class AssessmentAttempt(BaseModel):
    model_config = ConfigDict(frozen=True)

    attempt_id: str = Field(default_factory=lambda: _new_id("att"))
    user_id: str
    session_id: str
    quiz_artifact_id: str
    responses: dict[str, Any]
    submitted_at: datetime = Field(default_factory=_utcnow)


class FeedbackArtifact(BaseArtifact):
    artifact_type: Literal["FeedbackArtifact"] = "FeedbackArtifact"
    attempt_id: str
    score: float
    feedback_items: tuple[str, ...] = ()


class LearningProgressEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    progress_id: str = Field(default_factory=lambda: _new_id("prog"))
    user_id: str
    concept_id: str
    delta: float
    evidence_artifact_id: str
    recorded_at: datetime = Field(default_factory=_utcnow)
