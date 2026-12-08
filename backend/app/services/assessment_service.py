"""Assessment and deterministic/hybrid answer evaluation service."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

from ..bridge_language.models import QuizArtifact
from ..core.exceptions import AppException


@dataclass(frozen=True)
class QuestionEvaluation:
    question_id: str
    question_type: str
    is_correct: bool
    score: float
    max_score: float
    grading_method: Literal["deterministic", "ai_provider"]
    feedback: str


@dataclass(frozen=True)
class AssessmentEvaluationResult:
    quiz_id: str
    user_id: uuid.UUID
    total_score: float
    max_score: float
    evaluations: tuple[QuestionEvaluation, ...]
    evaluated_at: datetime


class AssessmentService:
    """Evaluates learner submissions with deterministic grading for objective questions."""

    def evaluate_submission(
        self,
        *,
        quiz: QuizArtifact,
        answers: dict[str, str],
        user_id: uuid.UUID,
        numerical_tolerance: float = 1e-3,
    ) -> AssessmentEvaluationResult:
        if not isinstance(answers, dict):
            raise AppException(
                "Answers must be a mapping of question_id to response.",
                error_code="INVALID_SUBMISSION",
                status_code=400,
            )

        evaluations: list[QuestionEvaluation] = []
        total_score = 0.0
        max_score = float(len(quiz.questions))

        for q in quiz.questions:
            submitted = str(answers.get(q.question_id, "")).strip()
            expected = q.correct_answer.strip()

            if q.question_type in {"mcq", "true_false"}:
                correct = submitted.lower() == expected.lower()
                score = 1.0 if correct else 0.0
                evaluations.append(
                    QuestionEvaluation(
                        question_id=q.question_id,
                        question_type=q.question_type,
                        is_correct=correct,
                        score=score,
                        max_score=1.0,
                        grading_method="deterministic",
                        feedback="Correct." if correct else f"Expected {expected!r}.",
                    )
                )
                total_score += score

            elif q.question_type == "numerical":
                try:
                    correct = abs(float(submitted) - float(expected)) <= numerical_tolerance
                except ValueError:
                    correct = False
                score = 1.0 if correct else 0.0
                evaluations.append(
                    QuestionEvaluation(
                        question_id=q.question_id,
                        question_type=q.question_type,
                        is_correct=correct,
                        score=score,
                        max_score=1.0,
                        grading_method="deterministic",
                        feedback="Correct." if correct else f"Expected numerical value {expected}.",
                    )
                )
                total_score += score

            else:
                # short_answer: deterministic exact/substring fallback when no AI grader is invoked
                correct = bool(submitted) and expected.lower() in submitted.lower()
                score = 1.0 if correct else 0.0
                evaluations.append(
                    QuestionEvaluation(
                        question_id=q.question_id,
                        question_type=q.question_type,
                        is_correct=correct,
                        score=score,
                        max_score=1.0,
                        grading_method="deterministic",
                        feedback="Matched key terms." if correct else "Key terms not matched.",
                    )
                )
                total_score += score

        return AssessmentEvaluationResult(
            quiz_id=quiz.artifact_id,
            user_id=user_id,
            total_score=total_score,
            max_score=max_score,
            evaluations=tuple(evaluations),
            evaluated_at=datetime.now(timezone.utc),
        )
