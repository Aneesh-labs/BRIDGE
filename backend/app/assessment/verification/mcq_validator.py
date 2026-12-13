"""MCQ structural validation, distractor distinctness, and answer-preserving shuffling."""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class McqValidationReport:
    valid: bool
    issues: tuple[str, ...] = ()


def validate_mcq_structure(options: list[str], correct_answer: str) -> McqValidationReport:
    issues: list[str] = []
    cleaned = [o.strip() for o in options if o and o.strip()]
    if len(cleaned) != 4:
        issues.append(f"expected_4_options_got_{len(cleaned)}")

    lowered = [o.lower() for o in cleaned]
    if len(set(lowered)) != len(cleaned):
        issues.append("duplicate_options")

    ans = correct_answer.strip()
    if not ans:
        issues.append("empty_correct_answer")
    elif ans not in cleaned:
        issues.append("correct_answer_not_in_options")

    return McqValidationReport(valid=len(issues) == 0, issues=tuple(issues))


def shuffle_options_preserving_answer(
    options: list[str],
    correct_answer: str,
    *,
    seed: int | str,
) -> tuple[list[str], int]:
    """Deterministically shuffle options and return (shuffled_options, correct_index)."""
    shuffled = [o.strip() for o in options]
    rng = random.Random(seed)
    rng.shuffle(shuffled)
    ans = correct_answer.strip()
    idx = shuffled.index(ans)
    return shuffled, idx
