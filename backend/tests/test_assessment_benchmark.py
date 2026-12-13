"""Unit 10 benchmark test verifying Assessment Engine output beats defective baseline."""

from __future__ import annotations

from app.assessment.metrics import evaluate_bank_quality
from tests.fixtures.assessment_defects import (
    CASE_A_DUPLICATE_CONCEPT_PAIR,
    CASE_B_NEAR_DUPLICATE_PAIR,
    CASE_C_PERFECT_SQUARE_DEFECT,
    CASE_C_VALID_MATH_QUESTION,
)


def test_benchmark_detects_defective_baseline_vs_clean_bank() -> None:
    defective_bank = [
        CASE_A_DUPLICATE_CONCEPT_PAIR[0],
        CASE_A_DUPLICATE_CONCEPT_PAIR[1],
        CASE_B_NEAR_DUPLICATE_PAIR[0],
        CASE_B_NEAR_DUPLICATE_PAIR[1],
        CASE_C_PERFECT_SQUARE_DEFECT,
    ]
    bad_rep = evaluate_bank_quality(questions=defective_bank)
    assert bad_rep.originality_rate < 1.0
    assert bad_rep.verification_pass_rate < 1.0

    clean_bank = [
        {**CASE_A_DUPLICATE_CONCEPT_PAIR[0], "difficulty": "medium", "quality_score": 92.0},
        {**CASE_B_NEAR_DUPLICATE_PAIR[0], "difficulty": "hard", "quality_score": 91.0},
        {**CASE_C_VALID_MATH_QUESTION, "difficulty": "very_challenging", "quality_score": 95.0},
    ]
    good_rep = evaluate_bank_quality(questions=clean_bank)
    assert good_rep.originality_rate == 1.0
    assert good_rep.verification_pass_rate == 1.0
    assert good_rep.distinct_concepts == 3
    assert good_rep.average_quality_score >= 90.0
