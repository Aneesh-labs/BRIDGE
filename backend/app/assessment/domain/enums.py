"""Assessment domain enumerations, subject domains, Bloom levels, difficulties, and 18 archetypes."""

from __future__ import annotations

from enum import Enum


class SubjectDomain(str, Enum):
    MATHEMATICS = "mathematics"
    PHYSICS = "physics"
    CHEMISTRY = "chemistry"
    BIOLOGY = "biology"
    SOCIAL_SCIENCE = "social_science"
    ENGLISH = "english"
    GENERAL = "general"


class BloomLevel(str, Enum):
    REMEMBER = "remember"
    UNDERSTAND = "understand"
    APPLY = "apply"
    ANALYZE = "analyze"
    EVALUATE = "evaluate"
    CREATE = "create"


class DifficultyBand(str, Enum):
    MEDIUM = "medium"
    HARD = "hard"
    VERY_CHALLENGING = "very_challenging"


class QuestionArchetype(str, Enum):
    CONCEPT_DISCRIMINATION = "concept_discrimination"
    BOUNDARY_CONDITION = "boundary_condition"
    ERROR_DIAGNOSIS = "error_diagnosis"
    CAUSAL_MECHANISM = "causal_mechanism"
    MULTI_STEP_NUMERICAL = "multi_step_numerical"
    INVERSE_REASONING = "inverse_reasoning"
    PROPORTIONAL_SCALING = "proportional_scaling"
    EXPERIMENTAL_DESIGN = "experimental_design"
    DATA_INTERPRETATION = "data_interpretation"
    SYSTEM_INTERACTION = "system_interaction"
    COUNTEREXAMPLE_CHECK = "counterexample_check"
    PROOF_STEP_JUSTIFICATION = "proof_step_justification"
    CONCEPT_TRANSFER = "concept_transfer"
    EXCEPTION_HANDLING = "exception_handling"
    CAUSE_AND_CONSEQUENCE = "cause_and_consequence"
    SOURCE_INFERENCE = "source_inference"
    COMPARATIVE_SYNTHESIS = "comparative_synthesis"
    ASSUMPTION_IDENTIFICATION = "assumption_identification"
