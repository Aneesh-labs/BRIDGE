"""Versioned, format-independent Universal Learning Representation (ULR) schema."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ULR_SCHEMA_VERSION = "1.0.0"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ULRSourceReference(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_id: str
    filename: str
    page_number: int | None = None
    section_path: tuple[str, ...] = ()
    segment_id: str


class ULRBaseObject(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    object_type: str
    schema_version: str = ULR_SCHEMA_VERSION
    source_ref: ULRSourceReference
    extraction_method: str
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    validation_status: Literal["valid", "unverified", "invalid"] = "unverified"
    created_at: datetime = Field(default_factory=_utcnow)


class ULRConcept(ULRBaseObject):
    object_type: Literal["concept"] = "concept"
    title: str
    summary: str = ""


class ULRDefinition(ULRBaseObject):
    object_type: Literal["definition"] = "definition"
    term: str
    statement: str


class ULRExplanation(ULRBaseObject):
    object_type: Literal["explanation"] = "explanation"
    topic: str
    body: str


class ULREquation(ULRBaseObject):
    object_type: Literal["equation"] = "equation"
    expression: str
    context: str = ""


class ULRExample(ULRBaseObject):
    object_type: Literal["example"] = "example"
    title: str
    body: str


class ULRQuestion(ULRBaseObject):
    object_type: Literal["question"] = "question"
    prompt: str


class ULRAnswer(ULRBaseObject):
    object_type: Literal["answer"] = "answer"
    question_id: str | None = None
    body: str


class ULRTable(ULRBaseObject):
    object_type: Literal["table"] = "table"
    raw_rows: tuple[str, ...]


class ULRDiagram(ULRBaseObject):
    object_type: Literal["diagram"] = "diagram"
    caption: str
    ocr_text: str = ""


class ULRRelationship(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    relationship_type: Literal["prerequisite", "related_concept", "contains"]
    source_object_id: str
    target_object_id: str
    source_ref: ULRSourceReference
    extraction_method: str
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class ULRDocument(BaseModel):
    """Top-level ULR container for a single processed source material."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = ULR_SCHEMA_VERSION
    source_id: str
    concepts: tuple[ULRConcept, ...] = ()
    definitions: tuple[ULRDefinition, ...] = ()
    explanations: tuple[ULRExplanation, ...] = ()
    equations: tuple[ULREquation, ...] = ()
    examples: tuple[ULRExample, ...] = ()
    questions: tuple[ULRQuestion, ...] = ()
    answers: tuple[ULRAnswer, ...] = ()
    tables: tuple[ULRTable, ...] = ()
    diagrams: tuple[ULRDiagram, ...] = ()
    relationships: tuple[ULRRelationship, ...] = ()
