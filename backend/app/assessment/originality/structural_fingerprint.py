"""Structural fingerprinting to catch template/parameter-swapped clones (Case A: Q3/Q18)."""

from __future__ import annotations

from dataclasses import dataclass

from .normalizer import content_tokens, normalize_prompt, skeletonize_numbers


@dataclass(frozen=True)
class StructuralFingerprint:
    concept_norm: str
    skeleton_tokens: frozenset[str]
    answer_norm: str
    has_numbers: bool

    def similarity(self, other: StructuralFingerprint) -> float:
        if not self.skeleton_tokens or not other.skeleton_tokens:
            return 0.0
        tok_sim = len(self.skeleton_tokens & other.skeleton_tokens) / len(
            self.skeleton_tokens | other.skeleton_tokens
        )
        concept_match = 1.0 if self.concept_norm and self.concept_norm == other.concept_norm else 0.0
        answer_match = 1.0 if self.answer_norm and self.answer_norm == other.answer_norm else 0.0
        score = 0.55 * tok_sim + 0.25 * concept_match + 0.20 * answer_match
        if concept_match and answer_match and tok_sim >= 0.32:
            return max(score, 0.72)
        return score


def build_structural_fingerprint(
    *,
    prompt: str,
    concept: str,
    correct_answer: str,
) -> StructuralFingerprint:
    skel = skeletonize_numbers(prompt)
    tokens = frozenset(content_tokens(prompt))
    return StructuralFingerprint(
        concept_norm=normalize_prompt(concept),
        skeleton_tokens=tokens,
        answer_norm=normalize_prompt(correct_answer),
        has_numbers="<num>" in skel,
    )
