"""Explanation consistency checks."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ExplanationReport:
    consistent: bool
    issues: tuple[str, ...] = ()


def validate_explanation_consistency(
    *,
    explanation: str,
    correct_answer: str,
) -> ExplanationReport:
    exp = explanation.strip()
    if len(exp) < 15:
        return ExplanationReport(consistent=False, issues=("explanation_too_short",))
    if not correct_answer.strip():
        return ExplanationReport(consistent=False, issues=("missing_correct_answer",))
    return ExplanationReport(consistent=True)
