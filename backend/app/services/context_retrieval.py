"""Deterministic lexical & structural context retrieval service."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from ..ulr.schema import ULRDocument


@dataclass(frozen=True)
class RetrievedContextItem:
    item_id: str
    kind: str
    text: str
    source_id: str
    filename: str
    page_number: int | None
    score: int
    is_original_material: bool


@dataclass(frozen=True)
class RetrievedContext:
    user_id: uuid.UUID
    query: str
    items: tuple[RetrievedContextItem, ...]
    sources_used: tuple[str, ...]
    total_chars: int


def _keyword_score(query_tokens: set[str], text: str) -> int:
    if not query_tokens:
        return 1
    lower = text.lower()
    return sum(1 for tok in query_tokens if tok in lower)


class ContextRetrievalService:
    """Retrieves bounded, ownership-scoped context from ULR documents."""

    def retrieve(
        self,
        *,
        user_id: uuid.UUID,
        query: str,
        ulr_docs: list[tuple[uuid.UUID, ULRDocument]],
        max_chars: int = 12000,
        max_items: int = 30,
    ) -> RetrievedContext:
        """Return relevant ULR items owned by `user_id`, bounded by `max_chars`."""
        tokens = {t.strip(".,?!:;").lower() for t in query.split() if len(t.strip(".,?!:;")) > 2}
        candidates: list[RetrievedContextItem] = []

        for owner_id, doc in ulr_docs:
            if owner_id != user_id:
                continue  # Strict ownership isolation
            for obj in (
                *doc.concepts,
                *doc.definitions,
                *doc.explanations,
                *doc.equations,
                *doc.examples,
            ):
                text = (
                    getattr(obj, "statement", None)
                    or getattr(obj, "body", None)
                    or getattr(obj, "expression", None)
                    or getattr(obj, "title", "")
                )
                score = _keyword_score(tokens, text)
                if score > 0 or not tokens:
                    candidates.append(
                        RetrievedContextItem(
                            item_id=obj.id,
                            kind=obj.object_type,
                            text=text,
                            source_id=obj.source_ref.source_id,
                            filename=obj.source_ref.filename,
                            page_number=obj.source_ref.page_number,
                            score=score,
                            is_original_material=True,
                        )
                    )

        candidates.sort(key=lambda c: (-c.score, c.item_id))
        selected: list[RetrievedContextItem] = []
        used_sources: list[str] = []
        total_chars = 0

        for item in candidates[:max_items]:
            if total_chars + len(item.text) > max_chars and selected:
                break
            selected.append(item)
            total_chars += len(item.text)
            if item.source_id not in used_sources:
                used_sources.append(item.source_id)

        return RetrievedContext(
            user_id=user_id,
            query=query,
            items=tuple(selected),
            sources_used=tuple(used_sources),
            total_chars=total_chars,
        )
