"""Archetype selection from the 18-archetype library tailored to subject and difficulty."""

from __future__ import annotations

from app.assessment.domain.enums import DifficultyBand, QuestionArchetype
from app.assessment.strategies.base import SubjectStrategy

_DIFFICULTY_FALLBACK_ARCHETYPES: dict[DifficultyBand, tuple[QuestionArchetype, ...]] = {
    DifficultyBand.MEDIUM: (
        QuestionArchetype.CONCEPT_DISCRIMINATION,
        QuestionArchetype.CAUSAL_MECHANISM,
        QuestionArchetype.CONCEPT_TRANSFER,
        QuestionArchetype.DATA_INTERPRETATION,
    ),
    DifficultyBand.HARD: (
        QuestionArchetype.MULTI_STEP_NUMERICAL,
        QuestionArchetype.ERROR_DIAGNOSIS,
        QuestionArchetype.BOUNDARY_CONDITION,
        QuestionArchetype.INVERSE_REASONING,
        QuestionArchetype.EXPERIMENTAL_DESIGN,
    ),
    DifficultyBand.VERY_CHALLENGING: (
        QuestionArchetype.COUNTEREXAMPLE_CHECK,
        QuestionArchetype.PROOF_STEP_JUSTIFICATION,
        QuestionArchetype.SYSTEM_INTERACTION,
        QuestionArchetype.COMPARATIVE_SYNTHESIS,
        QuestionArchetype.EXCEPTION_HANDLING,
    ),
}


def select_archetype(
    *,
    strategy: SubjectStrategy,
    difficulty: DifficultyBand,
    slot_index: int,
) -> QuestionArchetype:
    """Pick a diverse archetype combining subject preference and difficulty band."""
    preferred = strategy.preferred_archetypes
    diff_pool = _DIFFICULTY_FALLBACK_ARCHETYPES[difficulty]
    intersection = [a for a in preferred if a in diff_pool]
    pool = intersection if intersection else list(preferred)
    return pool[slot_index % len(pool)]
