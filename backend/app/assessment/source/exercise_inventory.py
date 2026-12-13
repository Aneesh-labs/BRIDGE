"""Exercise & backside-question exclusion inventory with provenance."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .classifier import ClassifiedSourceBlock, SourceContentType, classify_hierarchical_document
from .provenance import SourceProvenance

if TYPE_CHECKING:
    from app.ingestion.doc_intelligence import HierarchicalDocument

_SPLIT_QUESTION_RE = re.compile(
    r"(?=(?:^|\n)\s*(?:Q\.?\s*\d+|Question\s+\d+|\d{1,2}\s*[\.\)])\s+)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ExcludedExerciseItem:
    item_id: str
    content_type: SourceContentType
    text: str
    provenance: SourceProvenance


@dataclass(frozen=True)
class ExerciseExclusionInventory:
    source_id: str
    filename: str
    instructional_blocks: tuple[ClassifiedSourceBlock, ...] = ()
    excluded_blocks: tuple[ClassifiedSourceBlock, ...] = ()
    excluded_questions: tuple[ExcludedExerciseItem, ...] = ()
    type_counts: dict[str, int] = field(default_factory=dict)

    def excluded_prompt_texts(self) -> list[str]:
        return [item.text for item in self.excluded_questions if item.text]

    def to_filtered_context_dict(
        self,
        hdoc: HierarchicalDocument,
        *,
        max_sections: int = 50,
        max_chars_per_section: int = 2400,
    ) -> dict[str, Any]:
        """Build a clean document_context excluding exercise/answer-key sections."""
        allowed_ids = {b.provenance.section_id for b in self.instructional_blocks}
        clean_sections = [
            s.to_prompt_dict(max_body_chars=max_chars_per_section)
            for s in hdoc.sections
            if s.section_id in allowed_ids
        ][:max_sections]

        # Fallback if every section was classified as exercise (rare degenerate PDF)
        if not clean_sections and hdoc.sections:
            clean_sections = [
                s.to_prompt_dict(max_body_chars=max_chars_per_section)
                for s in hdoc.sections[:max_sections]
            ]

        return {
            "source_id": hdoc.source_id,
            "filename": hdoc.filename,
            "total_pages": hdoc.total_pages,
            "outline": list(hdoc.outline),
            "key_equations": list(hdoc.all_equations[:30]),
            "key_definitions": list(hdoc.all_definitions[:30]),
            "sections": clean_sections,
            "excluded_exercise_count": len(self.excluded_questions),
        }


def _extract_individual_questions(block: ClassifiedSourceBlock) -> list[ExcludedExerciseItem]:
    if block.content_type == SourceContentType.ANSWER_KEY:
        return [
            ExcludedExerciseItem(
                item_id=f"{block.block_id}:ans",
                content_type=block.content_type,
                text=block.text[:1500].strip(),
                provenance=block.provenance,
            )
        ]

    chunks = [c.strip() for c in _SPLIT_QUESTION_RE.split(block.text) if len(c.strip()) >= 15]
    if not chunks:
        chunks = [block.text.strip()] if block.text.strip() else []

    items: list[ExcludedExerciseItem] = []
    for idx, chunk in enumerate(chunks, start=1):
        items.append(
            ExcludedExerciseItem(
                item_id=f"{block.block_id}:ex_{idx}",
                content_type=block.content_type,
                text=chunk[:1000],
                provenance=block.provenance,
            )
        )
    return items


def build_exercise_inventory(hdoc: HierarchicalDocument) -> ExerciseExclusionInventory:
    """Partition a HierarchicalDocument into instructional blocks and excluded exercise items."""
    blocks = classify_hierarchical_document(hdoc)
    instructional: list[ClassifiedSourceBlock] = []
    excluded: list[ClassifiedSourceBlock] = []
    excluded_items: list[ExcludedExerciseItem] = []
    counts: dict[str, int] = {}

    for block in blocks:
        key = block.content_type.value
        counts[key] = counts.get(key, 0) + 1
        if block.content_type.is_excluded_assessment:
            excluded.append(block)
            excluded_items.extend(_extract_individual_questions(block))
        else:
            instructional.append(block)

    return ExerciseExclusionInventory(
        source_id=hdoc.source_id,
        filename=hdoc.filename,
        instructional_blocks=tuple(instructional),
        excluded_blocks=tuple(excluded),
        excluded_questions=tuple(excluded_items),
        type_counts=counts,
    )
