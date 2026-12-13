"""Academic answer verification package."""

from .answer_verifier import AnswerVerifier
from .explanation_validator import validate_explanation_consistency
from .mathematics import verify_math_claims_with_sympy
from .mcq_validator import shuffle_options_preserving_answer, validate_mcq_structure

__all__ = [
    "AnswerVerifier",
    "verify_math_claims_with_sympy",
    "validate_mcq_structure",
    "shuffle_options_preserving_answer",
    "validate_explanation_consistency",
]
