"""Global Originality & Deduplication Engine across batches, banks, and excluded exercises."""

from __future__ import annotations

from dataclasses import dataclass

from app.assessment.domain.models import CandidateQuestion

from .lexical_similarity import combined_lexical_similarity
from .normalizer import normalize_prompt
from .semantic_judge import heuristic_semantic_overlap
from .structural_fingerprint import StructuralFingerprint, build_structural_fingerprint


@dataclass(frozen=True)
class OriginalityCheckResult:
    is_original: bool
    duplicate_of: str | None = None
    match_type: str = "unique"  # "unique", "exact", "lexical", "structural", "semantic", "textbook_exercise"
    similarity_score: float = 0.0
    reason: str = ""


class OriginalityEngine:
    """Checks candidates against accepted questions, prior banks, and excluded textbook exercises."""

    def __init__(
        self,
        *,
        lexical_threshold: float = 0.56,
        structural_threshold: float = 0.68,
        semantic_threshold: float = 0.74,
        exercise_threshold: float = 0.55,
    ) -> None:
        self._lexical_threshold = lexical_threshold
        self._structural_threshold = structural_threshold
        self._semantic_threshold = semantic_threshold
        self._exercise_threshold = exercise_threshold
        self._accepted_norms: dict[str, str] = {}
        self._accepted_items: list[tuple[str, str, str, StructuralFingerprint]] = []
        self._excluded_exercises: list[tuple[str, str]] = []

    def register_excluded_exercises(self, exercise_texts: list[str]) -> None:
        for idx, text in enumerate(exercise_texts, start=1):
            norm = normalize_prompt(text)
            if len(norm) >= 12:
                self._excluded_exercises.append((f"excluded_ex_{idx}", text))

    def register_accepted(self, item_id: str, prompt: str, concept: str = "", correct_answer: str = "") -> None:
        norm = normalize_prompt(prompt)
        if norm:
            self._accepted_norms[norm] = item_id
            fp = build_structural_fingerprint(
                prompt=prompt,
                concept=concept,
                correct_answer=correct_answer,
            )
            self._accepted_items.append((item_id, prompt, concept, fp))

    def check_candidate(self, candidate: CandidateQuestion) -> OriginalityCheckResult:
        norm = normalize_prompt(candidate.prompt)
        if not norm:
            return OriginalityCheckResult(
                is_original=False,
                match_type="exact",
                similarity_score=1.0,
                reason="Empty prompt after normalization.",
            )

        if norm in self._accepted_norms:
            return OriginalityCheckResult(
                is_original=False,
                duplicate_of=self._accepted_norms[norm],
                match_type="exact",
                similarity_score=1.0,
                reason="Exact normalized prompt duplicate.",
            )

        # 1. Check against excluded textbook / backside exercises
        for ex_id, ex_text in self._excluded_exercises:
            lex = combined_lexical_similarity(candidate.prompt, ex_text)
            sem = heuristic_semantic_overlap(candidate.prompt, ex_text)
            if lex >= self._exercise_threshold or sem >= 0.78:
                return OriginalityCheckResult(
                    is_original=False,
                    duplicate_of=ex_id,
                    match_type="textbook_exercise",
                    similarity_score=round(max(lex, sem), 3),
                    reason="Too similar to excluded textbook/backside exercise.",
                )

        # 2. Check against accepted candidates/existing bank items
        cand_fp = build_structural_fingerprint(
            prompt=candidate.prompt,
            concept=candidate.concept,
            correct_answer=candidate.correct_answer,
        )
        for item_id, prev_prompt, prev_concept, prev_fp in self._accepted_items:
            lex = combined_lexical_similarity(candidate.prompt, prev_prompt)
            if lex >= self._lexical_threshold:
                return OriginalityCheckResult(
                    is_original=False,
                    duplicate_of=item_id,
                    match_type="lexical",
                    similarity_score=round(lex, 3),
                    reason="High lexical similarity to an already accepted question.",
                )
            struct_sim = cand_fp.similarity(prev_fp)
            if struct_sim >= self._structural_threshold:
                return OriginalityCheckResult(
                    is_original=False,
                    duplicate_of=item_id,
                    match_type="structural",
                    similarity_score=round(struct_sim, 3),
                    reason="Structural/template clone of an already accepted question.",
                )
            sem = heuristic_semantic_overlap(candidate.prompt, prev_prompt, candidate.concept, prev_concept)
            if sem >= self._semantic_threshold:
                return OriginalityCheckResult(
                    is_original=False,
                    duplicate_of=item_id,
                    match_type="semantic",
                    similarity_score=round(sem, 3),
                    reason="High semantic overlap with an already accepted question.",
                )

        return OriginalityCheckResult(is_original=True)
