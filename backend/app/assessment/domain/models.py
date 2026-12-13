"""Core domain dataclasses and Pydantic schemas for Assessment Intelligence Engine 1.0."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .enums import BloomLevel, DifficultyBand, QuestionArchetype, SubjectDomain


@dataclass(frozen=True)
class QuestionSlot:
    slot_id: str
    concept: str
    archetype: QuestionArchetype
    bloom_level: BloomLevel
    difficulty: DifficultyBand
    section_refs: tuple[str, ...] = ()
    requires_calculation: bool = False


@dataclass(frozen=True)
class AssessmentBlueprint:
    source_id: str
    filename: str
    subject_domain: SubjectDomain
    target_final_count: int
    candidate_pool_target: int
    batch_size: int
    slots: tuple[QuestionSlot, ...]
    concept_quotas: dict[str, int] = field(default_factory=dict)
    difficulty_distribution: dict[str, int] = field(default_factory=dict)
    bloom_distribution: dict[str, int] = field(default_factory=dict)


@dataclass
class CandidateQuestion:
    candidate_id: str
    batch_index: int
    prompt: str
    options: list[str]
    correct_answer: str
    concept: str
    explanation: str
    source_ref: str
    difficulty: DifficultyBand = DifficultyBand.MEDIUM
    bloom_level: BloomLevel = BloomLevel.APPLY
    archetype: QuestionArchetype = QuestionArchetype.CONCEPT_DISCRIMINATION
    slot_id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class QualityScoreBreakdown:
    conceptual_depth: float
    originality: float
    source_grounding: float
    distractor_quality: float
    clarity_and_unambiguity: float
    cognitive_rigor: float
    pedagogical_explanation: float
    total_score: float
    decision: str  # "ACCEPT", "REPAIR", "REJECT"
    hard_reject_reasons: tuple[str, ...] = ()
    feedback: str = ""


@dataclass(frozen=True)
class VerificationResult:
    passed: bool
    math_checked: bool
    math_valid: bool | None
    mcq_valid: bool
    explanation_consistent: bool
    issues: tuple[str, ...] = ()
    repaired_fields: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class FinalQuestion:
    q_id: str
    a_id: str
    question_id: str
    answer_id: str
    prompt: str
    options: list[str]
    correct_answer: str
    concept: str
    explanation: str
    source_ref: str
    difficulty: str
    bloom_level: str
    archetype: str
    quality_score: float
    verified: bool
    source_id: str = ""
    filename: str = ""

    def to_bank_dict(self) -> dict[str, Any]:
        return {
            "q_id": self.q_id,
            "a_id": self.a_id,
            "question_id": self.question_id,
            "answer_id": self.answer_id,
            "question_type": "mcq",
            "prompt": self.prompt,
            "options": list(self.options),
            "correct_answer": self.correct_answer,
            "concept": self.concept,
            "explanation": self.explanation,
            "source_ref": self.source_ref,
            "source_reference": self.source_ref,
            "difficulty": self.difficulty,
            "bloom_level": self.bloom_level,
            "archetype": self.archetype,
            "quality_score": round(self.quality_score, 2),
            "verified": self.verified,
            "source_id": self.source_id,
            "filename": self.filename,
        }
