"""Model-adaptive batch prompt input builder."""

from __future__ import annotations

from typing import Any

from app.assessment.domain.models import AssessmentBlueprint
from app.assessment.source.exercise_inventory import ExerciseExclusionInventory
from app.assessment.strategies import get_subject_strategy

from .batch_manager import SlotBatch


def build_batch_task_input(
    *,
    blueprint: AssessmentBlueprint,
    batch: SlotBatch,
    filtered_context: dict[str, Any],
    inventory: ExerciseExclusionInventory,
    avoid_prompts: list[str] | None = None,
    profile: str = "standard",
) -> dict[str, Any]:
    """Construct compact, model-adaptive task_input for CURATE_QUIZ_BATCH."""
    strategy = get_subject_strategy(blueprint.subject_domain)
    slot_specs = [
        {
            "slot_id": s.slot_id,
            "concept": s.concept,
            "archetype": s.archetype.value,
            "bloom_level": s.bloom_level.value,
            "difficulty": s.difficulty.value,
            "requires_calculation": s.requires_calculation,
        }
        for s in batch.slots
    ]

    # Economy profile receives a tighter excluded-stems list to save input tokens.
    max_excluded = 10 if profile == "economy" else 20
    max_avoid = 10 if profile == "economy" else 24

    return {
        "filename": blueprint.filename,
        "batch_index": batch.batch_index,
        "count": batch.count,
        "document_context": filtered_context,
        "blueprint_slots": slot_specs,
        "subject_guidance": {
            "domain": blueprint.subject_domain.value,
            "guidance": strategy.generation_guidance,
            "distractor_rules": list(strategy.distractor_rules),
        },
        "excluded_questions": [q[:160] for q in inventory.excluded_prompt_texts()[:max_excluded]],
        "avoid_prompts": [p[:140] for p in (avoid_prompts or [])[-max_avoid:]],
    }
