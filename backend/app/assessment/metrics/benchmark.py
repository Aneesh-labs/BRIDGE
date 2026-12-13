"""Deterministic Assessment Bank Benchmark evaluating originality, verification, diversity, and quality."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.assessment.domain.models import CandidateQuestion
from app.assessment.originality import OriginalityEngine
from app.assessment.verification import AnswerVerifier


@dataclass(frozen=True)
class AssessmentBenchmarkReport:
    total_questions: int
    originality_rate: float
    verification_pass_rate: float
    distinct_concepts: int
    concept_coverage_ratio: float
    difficulty_spread: dict[str, int]
    average_quality_score: float


def evaluate_bank_quality(
    *,
    questions: list[dict[str, Any]],
    excluded_exercises: list[str] | None = None,
) -> AssessmentBenchmarkReport:
    """Measure originality, verification pass rate, concept diversity, and difficulty spread."""
    if not questions:
        return AssessmentBenchmarkReport(
            total_questions=0,
            originality_rate=0.0,
            verification_pass_rate=0.0,
            distinct_concepts=0,
            concept_coverage_ratio=0.0,
            difficulty_spread={},
            average_quality_score=0.0,
        )

    orig = OriginalityEngine()
    if excluded_exercises:
        orig.register_excluded_exercises(excluded_exercises)
    verifier = AnswerVerifier()

    original_count = 0
    verified_count = 0
    concepts: set[str] = set()
    diff_spread: dict[str, int] = {}
    q_scores: list[float] = []

    for idx, q in enumerate(questions, start=1):
        cand = CandidateQuestion(
            candidate_id=str(q.get("q_id") or q.get("question_id") or f"Q_{idx:02d}"),
            batch_index=1,
            prompt=str(q.get("prompt") or ""),
            options=list(q.get("options") or []),
            correct_answer=str(q.get("correct_answer") or ""),
            concept=str(q.get("concept") or ""),
            explanation=str(q.get("explanation") or ""),
            source_ref=str(q.get("source_ref") or q.get("source_reference") or ""),
        )
        o_res = orig.check_candidate(cand)
        if o_res.is_original:
            original_count += 1
            orig.register_accepted(cand.candidate_id, cand.prompt, cand.concept, cand.correct_answer)

        v_res = verifier.verify(cand)
        if v_res.passed:
            verified_count += 1

        if cand.concept.strip():
            concepts.add(cand.concept.strip().lower())
        d_key = str(q.get("difficulty") or "unknown")
        diff_spread[d_key] = diff_spread.get(d_key, 0) + 1
        if "quality_score" in q:
            q_scores.append(float(q["quality_score"]))

    n = len(questions)
    return AssessmentBenchmarkReport(
        total_questions=n,
        originality_rate=round(original_count / n, 4),
        verification_pass_rate=round(verified_count / n, 4),
        distinct_concepts=len(concepts),
        concept_coverage_ratio=round(len(concepts) / n, 4),
        difficulty_spread=diff_spread,
        average_quality_score=round(sum(q_scores) / len(q_scores), 2) if q_scores else 0.0,
    )
