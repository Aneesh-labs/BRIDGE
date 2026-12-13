"""Text normalization and number-skeleton utilities for duplicate detection."""

from __future__ import annotations

import re

_LATEX_DELIM_RE = re.compile(r"\$\$?")
_PUNCT_RE = re.compile(r"[^\w\s<>]")
_NUM_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_WS_RE = re.compile(r"\s+")

_STOPWORDS = frozenset(
    {
        "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
        "of", "in", "on", "at", "to", "for", "with", "by", "from", "as",
        "which", "what", "when", "where", "who", "whom", "whose", "why", "how",
        "if", "then", "that", "this", "these", "those", "it", "its",
        "calculate", "determine", "find", "identify", "select", "choose",
        "following", "correct", "most", "appropriate", "should", "would", "could",
        "will", "can", "do", "does", "did", "has", "have", "had",
    }
)


def normalize_prompt(text: str) -> str:
    cleaned = _LATEX_DELIM_RE.sub("", text.lower())
    cleaned = _PUNCT_RE.sub(" ", cleaned)
    return _WS_RE.sub(" ", cleaned).strip()


def skeletonize_numbers(text: str) -> str:
    norm = normalize_prompt(text)
    return _NUM_RE.sub("<num>", norm)


def _light_stem(tok: str) -> str:
    if tok.startswith("<"):
        return tok
    for suffix in ("ing", "ed", "es", "s"):
        if len(tok) > len(suffix) + 3 and tok.endswith(suffix):
            return tok[: -len(suffix)]
    return tok


def content_tokens(text: str) -> tuple[str, ...]:
    norm = skeletonize_numbers(text)
    tokens = [_light_stem(t) for t in norm.split() if t not in _STOPWORDS and len(t) > 1]
    return tuple(tokens)
