"""Unit 1 regression tests capturing confirmed assessment defects and baseline grading contract."""

from __future__ import annotations

import uuid

from app.bridge_language.models import QuizArtifact
from app.services.assessment_service import AssessmentService
from tests.fixtures.assessment_defects import (
    CASE_A_DUPLICATE_CONCEPT_PAIR,
    CASE_B_NEAR_DUPLICATE_PAIR,
    CASE_C_PERFECT_SQUARE_DEFECT,
    CASE_C_VALID_MATH_QUESTION,
)


def _naive_norm(prompt: str) -> str:
    return " ".join(prompt.lower().split())


def test_naive_dedup_fails_to_catch_case_a_and_case_b() -> None:
    """Prove why legacy exact-string normalization let Q3/Q18 and Q13/Q14 pass."""
    q3, q18 = CASE_A_DUPLICATE_CONCEPT_PAIR
    q13, q14 = CASE_B_NEAR_DUPLICATE_PAIR
    assert _naive_norm(q3["prompt"]) != _naive_norm(q18["prompt"])
    assert _naive_norm(q13["prompt"]) != _naive_norm(q14["prompt"])


def test_case_c_defect_has_missing_option_and_math_error() -> None:
    """Document Case C: correct_answer not in options and explanation confuses n with sqrt(n)."""
    assert CASE_C_PERFECT_SQUARE_DEFECT["correct_answer"] not in CASE_C_PERFECT_SQUARE_DEFECT["options"]
    assert "sqrt(16) = 16" in CASE_C_PERFECT_SQUARE_DEFECT["explanation"]


def test_assessment_service_grading_contract_preserved() -> None:
    """Verify AssessmentService grades valid MCQs deterministically by option string."""
    quiz = QuizArtifact.model_validate(
        {
            "artifact_id": "quiz_test_unit1",
            "owner_user_id": str(uuid.uuid4()),
            "session_id": "sess_test_1",
            "task_id": "task_test_1",
            "source_label": "Ch 1 Number Systems.pdf",
            "difficulty": "adaptive",
            "questions": [
                {
                    "question_id": CASE_C_VALID_MATH_QUESTION["q_id"],
                    "question_type": "mcq",
                    "prompt": CASE_C_VALID_MATH_QUESTION["prompt"],
                    "options": CASE_C_VALID_MATH_QUESTION["options"],
                    "correct_answer": CASE_C_VALID_MATH_QUESTION["correct_answer"],
                    "explanation": CASE_C_VALID_MATH_QUESTION["explanation"],
                }
            ],
            "generated_by": "bridge_curated_bank",
        }
    )
    res_ok = AssessmentService().evaluate_submission(
        quiz=quiz,
        answers={"Q1_08": "15"},
        user_id=uuid.uuid4(),
    )
    assert res_ok.total_score == 1.0
    assert res_ok.evaluations[0].is_correct is True

    res_wrong = AssessmentService().evaluate_submission(
        quiz=quiz,
        answers={"Q1_08": "147"},
        user_id=uuid.uuid4(),
    )
    assert res_wrong.total_score == 0.0
    assert res_wrong.evaluations[0].is_correct is False
