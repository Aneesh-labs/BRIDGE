"""Small-batch slot partitioning (4-8 questions per batch) for higher reasoning quality."""

from __future__ import annotations

from dataclasses import dataclass

from app.assessment.domain.models import AssessmentBlueprint, QuestionSlot


@dataclass(frozen=True)
class SlotBatch:
    batch_index: int
    slots: tuple[QuestionSlot, ...]

    @property
    def count(self) -> int:
        return len(self.slots)


def partition_blueprint_batches(blueprint: AssessmentBlueprint) -> list[SlotBatch]:
    """Split blueprint slots into small batches of 4-8 questions."""
    size = max(4, min(8, blueprint.batch_size))
    batches: list[SlotBatch] = []
    slots = blueprint.slots
    for idx in range(0, len(slots), size):
        chunk = slots[idx : idx + size]
        batches.append(SlotBatch(batch_index=len(batches) + 1, slots=chunk))
    return batches
