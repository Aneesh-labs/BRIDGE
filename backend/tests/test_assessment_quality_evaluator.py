"""Unit 6 tests for Independent Quality Evaluator and weighted rubric."""

from __future__ import annotations

from app.assessment.domain.enums import BloomLevel, DifficultyBand
from app.assessment.domain.models import CandidateQuestion, VerificationResult
from app.assessment.evaluation import QualityExaminer
from app.assessment.originality.duplicate_detector import OriginalityCheckResult


def test_quality_examiner_accepts_strong_candidate_and_rejects_defective_one() -> None:
    examiner = QualityExaminer()
    strong = CandidateQuestion(
        candidate_id="cand_strong",
        batch_index=1,
        prompt="If a saturated aqueous solution of KNO3 at 353 K is cooled slowly to 293 K, why do pure crystals form before impurities?",
        options=[
            "Solubility of KNO3 drops sharply with temperature while trace impurities remain below saturation.",
            "KNO3 evaporates faster than water at 293 K.",
            "Impurities always decompose below 300 K.",
            "Cooling increases the solvent volume.",
        ],
        correct_answer="Solubility of KNO3 drops sharply with temperature while trace impurities remain below saturation.",
        concept="Crystallization",
        explanation="Crystallization exploits differential solubility: KNO3 exceeds saturation on cooling while minor impurities stay dissolved.",
        source_ref="Ch 5 Mixtures.pdf - Section 5.4",
        difficulty=DifficultyBand.HARD,
        bloom_level=BloomLevel.ANALYZE,
    )
    res_strong = examiner.evaluate(
        strong,
        originality_result=OriginalityCheckResult(is_original=True),
        verification_result=VerificationResult(passed=True, math_checked=False, math_valid=None, mcq_valid=True, explanation_consistent=True),
    )
    assert res_strong.decision == "ACCEPT"
    assert res_strong.total_score >= 85.0

    # Hard rejection override when duplicate or missing option
    dup = examiner.evaluate(
        strong,
        originality_result=OriginalityCheckResult(is_original=False, match_type="structural", duplicate_of="cand_01"),
    )
    assert dup.decision == "REJECT"
    assert "originality_failed:structural" in dup.hard_reject_reasons
