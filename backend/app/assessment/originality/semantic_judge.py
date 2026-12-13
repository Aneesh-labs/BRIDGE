"""Targeted semantic duplicate judge for borderline lexical/structural matches."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from .normalizer import content_tokens, normalize_prompt


def heuristic_semantic_overlap(prompt_a: str, prompt_b: str, concept_a: str = "", concept_b: str = "") -> float:
    """Deterministic semantic overlap score using stem tokens and shared concept anchors."""
    ta = set(content_tokens(prompt_a))
    tb = set(content_tokens(prompt_b))
    if not ta or not tb:
        return 0.0
    if min(len(ta), len(tb)) < 4:
        overlap = len(ta & tb) / len(ta | tb)
    else:
        overlap = len(ta & tb) / min(len(ta), len(tb))
    ca = normalize_prompt(concept_a)
    cb = normalize_prompt(concept_b)
    concept_bonus = 0.12 if ca and cb and ca == cb else 0.0
    return min(1.0, overlap * 0.88 + concept_bonus)


class SemanticDuplicateJudge:
    """Runs targeted semantic comparison only for borderline pairs (0.45 <= sim < 0.72)."""

    def __init__(self, llm_judge: Callable[[str, str], Awaitable[bool]] | None = None) -> None:
        self._llm_judge = llm_judge

    async def is_semantic_duplicate(
        self,
        prompt_a: str,
        prompt_b: str,
        *,
        concept_a: str = "",
        concept_b: str = "",
    ) -> tuple[bool, float]:
        score = heuristic_semantic_overlap(prompt_a, prompt_b, concept_a, concept_b)
        if score >= 0.78:
            return True, score
        if self._llm_judge is not None and 0.45 <= score < 0.78:
            verdict = await self._llm_judge(prompt_a, prompt_b)
            return verdict, max(score, 0.80 if verdict else score)
        return False, score
