"""Deterministic rubric scorer for CandidateQuestions."""

from __future__ import annotations

import re

from app.assessment.domain.enums import BloomLevel, DifficultyBand
from app.assessment.domain.models import CandidateQuestion, QualityScoreBreakdown, VerificationResult
from app.assessment.originality.duplicate_detector import OriginalityCheckResult

from .rubric import RubricThresholds, RubricWeights, classify_decision

_TRIVIAL_RECALL_RE = re.compile(
    r"^(?:what\s+is\s+the\s+definition\s+of|define\s+|who\s+discovered|in\s+which\s+year)\b",
    re.IGNORECASE,
)
_WEAK_OPTION_RE = re.compile(r"^(?:all\s+of\s+the\s+above|none\s+of\s+the\s+above|both\s+a\s+and\s+b)$", re.IGNORECASE)


def score_candidate_deterministically(
    candidate: CandidateQuestion,
    *,
    originality_result: OriginalityCheckResult | None = None,
    verification_result: VerificationResult | None = None,
    weights: RubricWeights = RubricWeights(),
    thresholds: RubricThresholds = RubricThresholds(),
) -> QualityScoreBreakdown:
    hard_rejects: list[str] = []
    feedback_parts: list[str] = []

    if originality_result is not None and not originality_result.is_original:
        hard_rejects.append(f"originality_failed:{originality_result.match_type}")

    distinct_opts = {o.strip().lower() for o in candidate.options if o.strip()}
    if len(candidate.options) != 4 or len(distinct_opts) < 4:
        hard_rejects.append("invalid_option_count_or_duplicates")

    if candidate.correct_answer.strip() not in [o.strip() for o in candidate.options]:
        hard_rejects.append("correct_answer_not_in_options")

    if verification_result is not None and not verification_result.passed:
        hard_rejects.append("verification_failed:" + ",".join(verification_result.issues[:3]))

    # 1. Conceptual depth (20)
    stem_len = len(candidate.prompt.strip())
    if _TRIVIAL_RECALL_RE.match(candidate.prompt.strip()):
        conceptual_depth = weights.conceptual_depth * 0.45
        feedback_parts.append("Stem reads like pure recall.")
    elif stem_len >= 70:
        conceptual_depth = weights.conceptual_depth * 0.95
    elif stem_len >= 40:
        conceptual_depth = weights.conceptual_depth * 0.80
    else:
        conceptual_depth = weights.conceptual_depth * 0.50
        feedback_parts.append("Stem is too terse for deep reasoning.")

    # 2. Originality (20)
    if originality_result is None or originality_result.is_original:
        originality = weights.originality * (1.0 - min(0.4, (originality_result.similarity_score if originality_result else 0.0)))
    else:
        originality = 0.0

    # 3. Source grounding (20)
    if candidate.source_ref.strip() and candidate.concept.strip():
        source_grounding = weights.source_grounding * 0.95
    elif candidate.concept.strip():
        source_grounding = weights.source_grounding * 0.70
        feedback_parts.append("Missing explicit source_ref.")
    else:
        source_grounding = weights.source_grounding * 0.40

    # 4. Distractor quality (15)
    weak_opts = sum(1 for o in candidate.options if _WEAK_OPTION_RE.match(o.strip()))
    if len(distinct_opts) == 4 and weak_opts == 0:
        distractor_quality = weights.distractor_quality * 0.92
    elif len(distinct_opts) == 4:
        distractor_quality = weights.distractor_quality * 0.65
        feedback_parts.append("Replace generic 'all/none of the above' options with substantive distractors.")
    else:
        distractor_quality = weights.distractor_quality * 0.25

    # 5. Clarity & unambiguity (10)
    has_q_mark_or_prompt = "?" in candidate.prompt or len(candidate.prompt.split()) >= 8
    clarity = weights.clarity_and_unambiguity * (0.95 if has_q_mark_or_prompt else 0.65)

    # 6. Cognitive rigor (10)
    if candidate.bloom_level in {BloomLevel.ANALYZE, BloomLevel.EVALUATE, BloomLevel.CREATE} or candidate.difficulty in {
        DifficultyBand.HARD,
        DifficultyBand.VERY_CHALLENGING,
    }:
        cognitive_rigor = weights.cognitive_rigor * 0.95
    elif candidate.bloom_level == BloomLevel.APPLY:
        cognitive_rigor = weights.cognitive_rigor * 0.85
    else:
        cognitive_rigor = weights.cognitive_rigor * 0.65

    # 7. Pedagogical explanation (5)
    exp_len = len(candidate.explanation.strip())
    if exp_len >= 45:
        ped_exp = weights.pedagogical_explanation
    elif exp_len >= 20:
        ped_exp = weights.pedagogical_explanation * 0.70
    else:
        ped_exp = weights.pedagogical_explanation * 0.20
        feedback_parts.append("Explanation is missing or too brief.")

    total = round(
        conceptual_depth
        + originality
        + source_grounding
        + distractor_quality
        + clarity
        + cognitive_rigor
        + ped_exp,
        2,
    )
    decision = classify_decision(
        total_score=total,
        hard_reject_reasons=tuple(hard_rejects),
        thresholds=thresholds,
    )
    return QualityScoreBreakdown(
        conceptual_depth=round(conceptual_depth, 2),
        originality=round(originality, 2),
        source_grounding=round(source_grounding, 2),
        distractor_quality=round(distractor_quality, 2),
        clarity_and_unambiguity=round(clarity, 2),
        cognitive_rigor=round(cognitive_rigor, 2),
        pedagogical_explanation=round(ped_exp, 2),
        total_score=total,
        decision=decision,
        hard_reject_reasons=tuple(hard_rejects),
        feedback=" ".join(feedback_parts),
    )
