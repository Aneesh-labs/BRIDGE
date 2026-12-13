"""CandidateGenerator: executes small-batch CURATE_QUIZ_BATCH calls and emits CandidateQuestions."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from app.assessment.domain.enums import BloomLevel, DifficultyBand, QuestionArchetype
from app.assessment.domain.models import AssessmentBlueprint, CandidateQuestion
from app.assessment.source.exercise_inventory import ExerciseExclusionInventory

from .batch_manager import partition_blueprint_batches
from .prompt_builder import build_batch_task_input

BatchCaller = Callable[[str, dict[str, Any]], Awaitable[tuple[dict[str, Any], str]]]


def _parse_enum(enum_cls: Any, raw: Any, default: Any) -> Any:
    val = str(raw or "").strip().lower()
    for member in enum_cls:
        if member.value == val:
            return member
    return default


class CandidateGenerator:
    """Generates a 1.3-1.5x candidate pool in small batches with temporary candidate IDs."""

    def __init__(self, call_operation: BatchCaller) -> None:
        self._call_operation = call_operation

    async def generate_pool(
        self,
        *,
        blueprint: AssessmentBlueprint,
        inventory: ExerciseExclusionInventory,
        filtered_context: dict[str, Any],
        profile: str = "standard",
        concurrency: int = 2,
    ) -> list[CandidateQuestion]:
        batches = partition_blueprint_batches(blueprint)
        candidates: list[CandidateQuestion] = []
        avoid_prompts: list[str] = []
        sem = asyncio.Semaphore(max(1, concurrency))

        # Run in controlled waves so later batches receive prior stems in avoid_prompts.
        for wave_start in range(0, len(batches), max(1, concurrency)):
            wave = batches[wave_start : wave_start + max(1, concurrency)]
            snapshot_avoid = list(avoid_prompts)

            async def _run_one(b: Any) -> list[CandidateQuestion]:
                async with sem:
                    task_input = build_batch_task_input(
                        blueprint=blueprint,
                        batch=b,
                        filtered_context=filtered_context,
                        inventory=inventory,
                        avoid_prompts=snapshot_avoid,
                        profile=profile,
                    )
                    payload, model_id = await self._call_operation("CURATE_QUIZ_BATCH", task_input)
                    raw_qs = list(payload.get("questions") or [])
                    out: list[CandidateQuestion] = []
                    for idx, raw_q in enumerate(raw_qs):
                        if not isinstance(raw_q, dict):
                            continue
                        prompt = str(raw_q.get("prompt") or "").strip()
                        options = [str(o).strip() for o in (raw_q.get("options") or []) if str(o).strip()]
                        correct = str(raw_q.get("correct_answer") or "").strip()
                        if not prompt or not options or not correct:
                            continue
                        slot = b.slots[idx] if idx < len(b.slots) else None
                        out.append(
                            CandidateQuestion(
                                candidate_id=f"cand_b{b.batch_index:02d}_{idx + 1:02d}",
                                batch_index=b.batch_index,
                                prompt=prompt,
                                options=options,
                                correct_answer=correct,
                                concept=str(raw_q.get("concept") or (slot.concept if slot else "Core Concept")).strip(),
                                explanation=str(raw_q.get("explanation") or "").strip(),
                                source_ref=str(raw_q.get("source_ref") or blueprint.filename).strip(),
                                difficulty=_parse_enum(
                                    DifficultyBand,
                                    raw_q.get("difficulty"),
                                    slot.difficulty if slot else DifficultyBand.MEDIUM,
                                ),
                                bloom_level=_parse_enum(
                                    BloomLevel,
                                    raw_q.get("bloom_level"),
                                    slot.bloom_level if slot else BloomLevel.APPLY,
                                ),
                                archetype=_parse_enum(
                                    QuestionArchetype,
                                    raw_q.get("archetype"),
                                    slot.archetype if slot else QuestionArchetype.CONCEPT_DISCRIMINATION,
                                ),
                                slot_id=slot.slot_id if slot else "",
                                metadata={"model_id": model_id},
                            )
                        )
                    return out

            wave_results = await asyncio.gather(*(_run_one(b) for b in wave))
            for batch_cands in wave_results:
                for cand in batch_cands:
                    candidates.append(cand)
                    avoid_prompts.append(cand.prompt)

        return candidates
