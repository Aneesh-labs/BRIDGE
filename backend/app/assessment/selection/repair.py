"""Bounded targeted repair (max 2 attempts per candidate)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from app.assessment.domain.models import CandidateQuestion, QualityScoreBreakdown, VerificationResult

RepairCallback = Callable[[CandidateQuestion, list[str]], Awaitable[CandidateQuestion | None]]


class BoundedRepairService:
    """Attempts at most `max_attempts` (default 2) targeted repairs for REPAIR-tier candidates."""

    def __init__(self, *, max_attempts: int = 2, repair_callback: RepairCallback | None = None) -> None:
        self._max_attempts = max(1, min(2, max_attempts))
        self._repair_callback = repair_callback

    async def repair(
        self,
        candidate: CandidateQuestion,
        *,
        quality: QualityScoreBreakdown,
        verification: VerificationResult,
    ) -> tuple[CandidateQuestion, int]:
        current = candidate
        attempts = 0
        issues = list(verification.issues)
        if quality.feedback:
            issues.append(quality.feedback)

        while attempts < self._max_attempts:
            attempts += 1
            # Deterministic lightweight cleanup first (e.g. pad explanation or strip whitespace)
            cleaned_opts = [o.strip() for o in current.options if o.strip()]
            if len(cleaned_opts) == 4 and current.correct_answer.strip() in cleaned_opts and len(current.explanation.strip()) < 20:
                current = CandidateQuestion(
                    candidate_id=current.candidate_id,
                    batch_index=current.batch_index,
                    prompt=current.prompt.strip(),
                    options=cleaned_opts,
                    correct_answer=current.correct_answer.strip(),
                    concept=current.concept.strip() or "Core Concept",
                    explanation=f"{current.concept}: {current.correct_answer} follows directly from {current.source_ref}.",
                    source_ref=current.source_ref.strip() or "Source Material",
                    difficulty=current.difficulty,
                    bloom_level=current.bloom_level,
                    archetype=current.archetype,
                    slot_id=current.slot_id,
                    metadata={**current.metadata, "repaired": True},
                )
                return current, attempts

            if self._repair_callback is not None:
                updated = await self._repair_callback(current, issues)
                if updated is not None:
                    current = updated
                    continue
            break

        return current, attempts
