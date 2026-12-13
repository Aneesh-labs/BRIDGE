"""Weighted quality rubric (100 pts) and configurable acceptance thresholds."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RubricWeights:
    conceptual_depth: float = 20.0
    originality: float = 20.0
    source_grounding: float = 20.0
    distractor_quality: float = 15.0
    clarity_and_unambiguity: float = 10.0
    cognitive_rigor: float = 10.0
    pedagogical_explanation: float = 5.0


@dataclass(frozen=True)
class RubricThresholds:
    priority_accept_min: float = 90.0
    accept_min: float = 80.0
    repair_min: float = 70.0


def classify_decision(
    *,
    total_score: float,
    hard_reject_reasons: tuple[str, ...],
    thresholds: RubricThresholds = RubricThresholds(),
) -> str:
    if hard_reject_reasons:
        return "REJECT"
    if total_score >= thresholds.accept_min:
        return "ACCEPT"
    if total_score >= thresholds.repair_min:
        return "REPAIR"
    return "REJECT"
