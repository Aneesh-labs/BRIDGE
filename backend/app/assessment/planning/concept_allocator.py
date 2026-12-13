"""Concept extraction and per-concept quota allocation to prevent repetitive banks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.assessment.source.exercise_inventory import ExerciseExclusionInventory


@dataclass(frozen=True)
class ConceptAllocation:
    concepts: tuple[str, ...]
    quotas: dict[str, int]
    section_map: dict[str, tuple[str, ...]]


def allocate_concepts(
    *,
    inventory: ExerciseExclusionInventory,
    knowledge_content: dict[str, Any] | None = None,
    total_slots: int = 70,
    max_per_concept: int = 4,
) -> ConceptAllocation:
    """Build a balanced list of target concepts with upper-bound quotas."""
    ordered_concepts: list[str] = []
    seen_lower: set[str] = set()
    section_map: dict[str, list[str]] = {}

    def _add(name: str, sec_title: str = "") -> None:
        cleaned = " ".join(name.strip().split())
        if len(cleaned) < 3:
            return
        key = cleaned.lower()
        if key not in seen_lower:
            seen_lower.add(key)
            ordered_concepts.append(cleaned)
            section_map[cleaned] = []
        if sec_title and sec_title not in section_map.get(cleaned, []):
            section_map.setdefault(cleaned, []).append(sec_title)

    if isinstance(knowledge_content, dict):
        for c in knowledge_content.get("concepts") or []:
            if isinstance(c, dict) and c.get("title"):
                _add(str(c["title"]), str(c.get("source_ref") or ""))
        for f in knowledge_content.get("formulas") or []:
            if isinstance(f, dict) and f.get("name"):
                _add(str(f["name"]), str(f.get("source_ref") or ""))
        for d in knowledge_content.get("definitions") or []:
            if isinstance(d, dict) and d.get("term"):
                _add(str(d["term"]), str(d.get("source_ref") or ""))

    for blk in inventory.instructional_blocks:
        if blk.provenance.section_title:
            _add(blk.provenance.section_title, blk.provenance.section_title)

    if not ordered_concepts:
        _add(inventory.filename or "Core Concepts")

    # Compute fair quotas: never let one concept dominate unless the chapter has very few concepts.
    n_concepts = len(ordered_concepts)
    effective_cap = max(max_per_concept, (total_slots + n_concepts - 1) // n_concepts)
    quotas: dict[str, int] = {c: 0 for c in ordered_concepts}
    assigned = 0
    idx = 0
    while assigned < total_slots:
        concept = ordered_concepts[idx % n_concepts]
        if quotas[concept] < effective_cap:
            quotas[concept] += 1
            assigned += 1
        idx += 1
        if idx > total_slots * max(2, n_concepts):
            break

    return ConceptAllocation(
        concepts=tuple(ordered_concepts),
        quotas=quotas,
        section_map={k: tuple(v) for k, v in section_map.items()},
    )
