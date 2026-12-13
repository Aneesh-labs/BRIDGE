"""Assessment Blueprint Engine: plans concept coverage, Bloom levels, difficulties, and batch slots."""

from __future__ import annotations

from typing import Any

from app.assessment.domain.enums import BloomLevel, DifficultyBand, QuestionArchetype
from app.assessment.domain.models import AssessmentBlueprint, QuestionSlot
from app.assessment.source.exercise_inventory import ExerciseExclusionInventory
from app.assessment.strategies import detect_subject_domain, get_subject_strategy

from .archetype_selector import select_archetype
from .concept_allocator import allocate_concepts

_DEFAULT_DIFFICULTY_RATIOS: tuple[tuple[DifficultyBand, float], ...] = (
    (DifficultyBand.MEDIUM, 0.40),
    (DifficultyBand.HARD, 0.40),
    (DifficultyBand.VERY_CHALLENGING, 0.20),
)

_QUANTITATIVE_ARCHETYPES = frozenset(
    {
        QuestionArchetype.MULTI_STEP_NUMERICAL,
        QuestionArchetype.PROPORTIONAL_SCALING,
        QuestionArchetype.INVERSE_REASONING,
    }
)


def build_assessment_blueprint(
    *,
    inventory: ExerciseExclusionInventory,
    knowledge_content: dict[str, Any] | None = None,
    target_final_count: int = 50,
    overgeneration_factor: float = 1.4,
    batch_size: int = 6,
) -> AssessmentBlueprint:
    """Create a structured AssessmentBlueprint with 1.3-1.5x candidate pool and balanced slots."""
    clamped_factor = max(1.3, min(1.5, overgeneration_factor))
    candidate_pool_target = max(target_final_count, int(round(target_final_count * clamped_factor)))
    clamped_batch = max(4, min(8, batch_size))

    sample_text = "\n".join(b.text[:400] for b in inventory.instructional_blocks[:12])
    outline = tuple(b.provenance.section_title for b in inventory.instructional_blocks)
    domain = detect_subject_domain(inventory.filename, outline, sample_text)
    strategy = get_subject_strategy(domain)

    allocation = allocate_concepts(
        inventory=inventory,
        knowledge_content=knowledge_content,
        total_slots=candidate_pool_target,
    )

    # Expand concept slots in round-robin order so batches cover the entire chapter evenly.
    expanded_concepts: list[str] = []
    remaining = dict(allocation.quotas)
    while len(expanded_concepts) < candidate_pool_target:
        progressed = False
        for c in allocation.concepts:
            if remaining.get(c, 0) > 0:
                expanded_concepts.append(c)
                remaining[c] -= 1
                progressed = True
                if len(expanded_concepts) >= candidate_pool_target:
                    break
        if not progressed:
            break

    # Build difficulty schedule
    diff_schedule: list[DifficultyBand] = []
    for band, ratio in _DEFAULT_DIFFICULTY_RATIOS:
        diff_schedule.extend([band] * max(1, int(round(candidate_pool_target * ratio))))
    while len(diff_schedule) < candidate_pool_target:
        diff_schedule.append(DifficultyBand.HARD)
    diff_schedule = diff_schedule[:candidate_pool_target]

    # Build Bloom schedule from strategy weights (excluding pure REMEMBER by default)
    bloom_order = list(strategy.bloom_weights.keys()) or [
        BloomLevel.UNDERSTAND,
        BloomLevel.APPLY,
        BloomLevel.ANALYZE,
        BloomLevel.EVALUATE,
    ]

    slots: list[QuestionSlot] = []
    diff_counts: dict[str, int] = {}
    bloom_counts: dict[str, int] = {}

    for idx in range(candidate_pool_target):
        concept = expanded_concepts[idx % len(expanded_concepts)]
        diff = diff_schedule[(idx * 7) % len(diff_schedule)]
        bloom = bloom_order[idx % len(bloom_order)]
        archetype = select_archetype(strategy=strategy, difficulty=diff, slot_index=idx)
        req_calc = strategy.requires_sympy_verification and archetype in _QUANTITATIVE_ARCHETYPES
        slots.append(
            QuestionSlot(
                slot_id=f"slot_{idx + 1:03d}",
                concept=concept,
                archetype=archetype,
                bloom_level=bloom,
                difficulty=diff,
                section_refs=allocation.section_map.get(concept, ()),
                requires_calculation=req_calc,
            )
        )
        diff_counts[diff.value] = diff_counts.get(diff.value, 0) + 1
        bloom_counts[bloom.value] = bloom_counts.get(bloom.value, 0) + 1

    return AssessmentBlueprint(
        source_id=inventory.source_id,
        filename=inventory.filename,
        subject_domain=domain,
        target_final_count=target_final_count,
        candidate_pool_target=candidate_pool_target,
        batch_size=clamped_batch,
        slots=tuple(slots),
        concept_quotas=allocation.quotas,
        difficulty_distribution=diff_counts,
        bloom_distribution=bloom_counts,
    )
