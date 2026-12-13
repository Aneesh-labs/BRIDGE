"""AnswerVerifier orchestrating MCQ, SymPy math, and explanation verification."""

from __future__ import annotations

from app.assessment.domain.models import CandidateQuestion, VerificationResult

from .explanation_validator import validate_explanation_consistency
from .mathematics import verify_math_claims_with_sympy
from .mcq_validator import validate_mcq_structure


class AnswerVerifier:
    """Independently verifies candidate answers before acceptance into the final bank."""

    def verify(self, candidate: CandidateQuestion) -> VerificationResult:
        issues: list[str] = []

        mcq_rep = validate_mcq_structure(candidate.options, candidate.correct_answer)
        if not mcq_rep.valid:
            issues.extend(mcq_rep.issues)

        math_rep = verify_math_claims_with_sympy(
            prompt=candidate.prompt,
            correct_answer=candidate.correct_answer,
            explanation=candidate.explanation,
        )
        if math_rep.checked and not math_rep.valid:
            issues.extend(math_rep.issues)

        exp_rep = validate_explanation_consistency(
            explanation=candidate.explanation,
            correct_answer=candidate.correct_answer,
        )
        if not exp_rep.consistent:
            issues.extend(exp_rep.issues)

        return VerificationResult(
            passed=len(issues) == 0,
            math_checked=math_rep.checked,
            math_valid=math_rep.valid if math_rep.checked else None,
            mcq_valid=mcq_rep.valid,
            explanation_consistent=exp_rep.consistent,
            issues=tuple(issues),
        )
