"""QualityExaminer: independent rubric evaluator."""

from __future__ import annotations

from app.assessment.domain.models import CandidateQuestion, QualityScoreBreakdown, VerificationResult
from app.assessment.originality.duplicate_detector import OriginalityCheckResult

from .quality_scorer import score_candidate_deterministically
from .rubric import RubricThresholds, RubricWeights


class QualityExaminer:
    """Evaluates candidate questions against the weighted rubric and hard rejection overrides."""

    def __init__(
        self,
        *,
        weights: RubricWeights = RubricWeights(),
        thresholds: RubricThresholds = RubricThresholds(),
    ) -> None:
        self._weights = weights
        self._thresholds = thresholds

    def evaluate(
        self,
        candidate: CandidateQuestion,
        *,
        originality_result: OriginalityCheckResult | None = None,
        verification_result: VerificationResult | None = None,
    ) -> QualityScoreBreakdown:
        return score_candidate_deterministically(
            candidate,
            originality_result=originality_result,
            verification_result=verification_result,
            weights=self._weights,
            thresholds=self._thresholds,
        )
