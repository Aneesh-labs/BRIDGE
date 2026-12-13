"""Diversity-aware final bank selection with stable q_id/a_id assignment only after acceptance."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.assessment.domain.models import (
    AssessmentBlueprint,
    CandidateQuestion,
    FinalQuestion,
    QualityScoreBreakdown,
)
from app.assessment.verification.mcq_validator import shuffle_options_preserving_answer


@dataclass(frozen=True)
class BankSelectionResult:
    questions: tuple[FinalQuestion, ...]
    target_count: int
    accepted_count: int
    insufficient_valid_count: bool
    shortfall_reason: str = ""
    difficulty_distribution: dict[str, int] = field(default_factory=dict)
    bloom_distribution: dict[str, int] = field(default_factory=dict)


def select_diverse_final_bank(
    *,
    scored_candidates: list[tuple[CandidateQuestion, QualityScoreBreakdown]],
    blueprint: AssessmentBlueprint,
    source_id: str,
    filename: str,
    target_count: int = 50,
    max_per_concept: int = 4,
) -> BankSelectionResult:
    """Select up to `target_count` diverse, verified candidates and assign final q_id/a_id."""
    eligible = [
        (cand, score)
        for cand, score in scored_candidates
        if score.decision == "ACCEPT" and not score.hard_reject_reasons
    ]
    # Sort highest quality first, preserving deterministic tie-breaking
    eligible.sort(key=lambda pair: (-pair[1].total_score, pair[0].batch_index, pair[0].candidate_id))

    selected: list[tuple[CandidateQuestion, QualityScoreBreakdown]] = []
    used_ids: set[str] = set()
    concept_counts: dict[str, int] = {}

    # Pass 1: Enforce strict concept diversity cap
    for cand, score in eligible:
        if len(selected) >= target_count:
            break
        ckey = cand.concept.strip().lower()
        if concept_counts.get(ckey, 0) >= max_per_concept:
            continue
        selected.append((cand, score))
        used_ids.add(cand.candidate_id)
        concept_counts[ckey] = concept_counts.get(ckey, 0) + 1

    # Pass 2: If still below target_count, fill from remaining *valid* ACCEPT candidates (never rejected ones)
    if len(selected) < target_count:
        for cand, score in eligible:
            if len(selected) >= target_count:
                break
            if cand.candidate_id in used_ids:
                continue
            selected.append((cand, score))
            used_ids.add(cand.candidate_id)

    final_questions: list[FinalQuestion] = []
    diff_dist: dict[str, int] = {}
    bloom_dist: dict[str, int] = {}

    for idx, (cand, score) in enumerate(selected, start=1):
        q_id = f"Q_{idx:02d}"
        a_id = f"A_{idx:02d}"
        shuffled_opts, _ans_idx = shuffle_options_preserving_answer(
            cand.options,
            cand.correct_answer,
            seed=f"{source_id}:{q_id}:{cand.prompt[:32]}",
        )
        final_questions.append(
            FinalQuestion(
                q_id=q_id,
                a_id=a_id,
                question_id=q_id,
                answer_id=a_id,
                prompt=cand.prompt,
                options=shuffled_opts,
                correct_answer=cand.correct_answer.strip(),
                concept=cand.concept,
                explanation=cand.explanation,
                source_ref=cand.source_ref,
                difficulty=cand.difficulty.value,
                bloom_level=cand.bloom_level.value,
                archetype=cand.archetype.value,
                quality_score=score.total_score,
                verified=True,
                source_id=source_id,
                filename=filename,
            )
        )
        diff_dist[cand.difficulty.value] = diff_dist.get(cand.difficulty.value, 0) + 1
        bloom_dist[cand.bloom_level.value] = bloom_dist.get(cand.bloom_level.value, 0) + 1

    shortfall = len(final_questions) < target_count
    reason = (
        f"Only {len(final_questions)} of {target_count} candidates passed originality, quality, and verification checks."
        if shortfall
        else ""
    )

    return BankSelectionResult(
        questions=tuple(final_questions),
        target_count=target_count,
        accepted_count=len(final_questions),
        insufficient_valid_count=shortfall,
        shortfall_reason=reason,
        difficulty_distribution=diff_dist,
        bloom_distribution=bloom_dist,
    )
