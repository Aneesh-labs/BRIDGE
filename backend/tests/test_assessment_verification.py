"""Unit 7 tests for Academic Answer Verification (SymPy math, Case C defect, option shuffling)."""

from __future__ import annotations

import uuid

from app.assessment.domain.models import CandidateQuestion
from app.assessment.verification import AnswerVerifier, shuffle_options_preserving_answer
from app.bridge_language.models import QuizArtifact
from app.services.assessment_service import AssessmentService
from tests.fixtures.assessment_defects import CASE_C_PERFECT_SQUARE_DEFECT, CASE_C_VALID_MATH_QUESTION


def _cand(raw: dict, cid: str) -> CandidateQuestion:
    return CandidateQuestion(
        candidate_id=cid,
        batch_index=1,
        prompt=raw["prompt"],
        options=list(raw["options"]),
        correct_answer=raw["correct_answer"],
        concept=raw["concept"],
        explanation=raw["explanation"],
        source_ref=raw["source_ref"],
    )


def test_answer_verifier_rejects_case_c_perfect_square_defect() -> None:
    verifier = AnswerVerifier()
    bad = _cand(CASE_C_PERFECT_SQUARE_DEFECT, "cand_bad")
    res = verifier.verify(bad)
    assert res.passed is False
    assert res.mcq_valid is False
    assert res.math_checked is True
    assert res.math_valid is False
    assert "correct_answer_not_in_options" in res.issues
    assert any("explanation_math_mismatch" in i for i in res.issues)


def test_answer_verifier_accepts_valid_math_and_preserves_answer_on_shuffle() -> None:
    verifier = AnswerVerifier()
    good = _cand(CASE_C_VALID_MATH_QUESTION, "cand_good")
    res = verifier.verify(good)
    assert res.passed is True
    assert res.mcq_valid is True
    assert res.math_checked is True
    assert res.math_valid is True

    shuffled, ans_idx = shuffle_options_preserving_answer(good.options, good.correct_answer, seed="q1_08")
    assert shuffled[ans_idx] == good.correct_answer

    quiz = QuizArtifact.model_validate(
        {
            "artifact_id": "quiz_shuffled",
            "owner_user_id": str(uuid.uuid4()),
            "session_id": "sess_s",
            "task_id": "task_s",
            "source_label": "Ch 1",
            "difficulty": "adaptive",
            "questions": [
                {
                    "question_id": "Q1_08",
                    "question_type": "mcq",
                    "prompt": good.prompt,
                    "options": shuffled,
                    "correct_answer": good.correct_answer,
                    "explanation": good.explanation,
                }
            ],
            "generated_by": "bridge_assessment_engine",
        }
    )
    eval_res = AssessmentService().evaluate_submission(
        quiz=quiz,
        answers={"Q1_08": shuffled[ans_idx]},
        user_id=uuid.uuid4(),
    )
    assert eval_res.total_score == 1.0
