"""Lexical similarity metrics (token Jaccard + character n-gram Jaccard)."""

from __future__ import annotations

from .normalizer import content_tokens, normalize_prompt


def token_jaccard(a: str, b: str) -> float:
    ta = set(content_tokens(a))
    tb = set(content_tokens(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def ngram_jaccard(a: str, b: str, n: int = 4) -> float:
    na = normalize_prompt(a)
    nb = normalize_prompt(b)
    if len(na) < n or len(nb) < n:
        return 1.0 if na == nb else 0.0
    ga = {na[i : i + n] for i in range(len(na) - n + 1)}
    gb = {nb[i : i + n] for i in range(len(nb) - n + 1)}
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / len(ga | gb)


def combined_lexical_similarity(a: str, b: str) -> float:
    """Weighted blend favoring content-token overlap with character n-gram robustness."""
    tj = token_jaccard(a, b)
    ng = ngram_jaccard(a, b, n=4)
    return 0.65 * tj + 0.35 * ng
