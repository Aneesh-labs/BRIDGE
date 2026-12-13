"""Global originality and deduplication engine."""

from .duplicate_detector import OriginalityCheckResult, OriginalityEngine
from .lexical_similarity import combined_lexical_similarity, ngram_jaccard, token_jaccard
from .normalizer import content_tokens, normalize_prompt, skeletonize_numbers
from .semantic_judge import SemanticDuplicateJudge, heuristic_semantic_overlap
from .structural_fingerprint import StructuralFingerprint, build_structural_fingerprint

__all__ = [
    "OriginalityCheckResult",
    "OriginalityEngine",
    "StructuralFingerprint",
    "SemanticDuplicateJudge",
    "normalize_prompt",
    "skeletonize_numbers",
    "content_tokens",
    "token_jaccard",
    "ngram_jaccard",
    "combined_lexical_similarity",
    "build_structural_fingerprint",
    "heuristic_semantic_overlap",
]
