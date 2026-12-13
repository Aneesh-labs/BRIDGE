"""Unit 4 tests for small-batch candidate generation with temporary IDs."""

from __future__ import annotations

from typing import Any

import pytest

from app.assessment.generation import CandidateGenerator, partition_blueprint_batches
from app.assessment.planning import build_assessment_blueprint
from app.assessment.source import build_exercise_inventory
from app.ingestion.doc_intelligence import HierarchicalDocument, SectionNode


@pytest.mark.anyio
async def test_candidate_generator_runs_small_batches_with_temp_ids() -> None:
    hdoc = HierarchicalDocument(
        source_id="src_gen",
        filename="Physics_Motion.pdf",
        content_hash="hash_gen",
        total_pages=4,
        outline=("Kinematics", "Newton's Laws"),
        sections=(
            SectionNode(
                section_id="sec_1",
                title="Kinematics",
                level=1,
                page_start=1,
                page_end=2,
                section_path=("Kinematics",),
                body_text="Velocity is rate of change of displacement. Acceleration is rate of change of velocity.",
                equations=("v = u + a*t",),
                definitions=(),
                segment_ids=("seg_1",),
            ),
            SectionNode(
                section_id="sec_2",
                title="Newton's Laws",
                level=1,
                page_start=3,
                page_end=4,
                section_path=("Newton's Laws",),
                body_text="Force equals mass times acceleration for constant mass systems.",
                equations=("F = m*a",),
                definitions=(),
                segment_ids=("seg_2",),
            ),
        ),
        all_equations=("v = u + a*t", "F = m*a"),
        all_definitions=(),
    )
    inv = build_exercise_inventory(hdoc)
    bp = build_assessment_blueprint(inventory=inv, target_final_count=10, overgeneration_factor=1.4, batch_size=5)
    batches = partition_blueprint_batches(bp)
    assert all(len(b.slots) <= 8 for b in batches)
    assert bp.candidate_pool_target == 14

    calls: list[dict[str, Any]] = []

    async def fake_caller(op: str, task_input: dict[str, Any]) -> tuple[dict[str, Any], str]:
        assert op == "CURATE_QUIZ_BATCH"
        calls.append(task_input)
        b_idx = task_input["batch_index"]
        slots = task_input["blueprint_slots"]
        qs = []
        for i, s in enumerate(slots, start=1):
            qs.append(
                {
                    "q_id": f"TEMP_{b_idx}_{i}",
                    "a_id": f"TEMPA_{b_idx}_{i}",
                    "prompt": f"Original question for {s['concept']} ({s['slot_id']})?",
                    "options": ["Option A", "Option B", "Option C", "Option D"],
                    "correct_answer": "Option A",
                    "concept": s["concept"],
                    "difficulty": s["difficulty"],
                    "bloom_level": s["bloom_level"],
                    "archetype": s["archetype"],
                    "explanation": "Derived from source equations.",
                    "source_ref": "Physics_Motion.pdf",
                }
            )
        return {"batch_index": b_idx, "questions": qs}, "fake-gemini-flash"

    gen = CandidateGenerator(fake_caller)
    pool = await gen.generate_pool(
        blueprint=bp,
        inventory=inv,
        filtered_context=inv.to_filtered_context_dict(hdoc),
        profile="economy",
        concurrency=1,
    )
    assert len(pool) == 14
    assert all(c.candidate_id.startswith("cand_b") for c in pool)
    # Later wave receives avoid_prompts from earlier wave
    assert len(calls[-1]["avoid_prompts"]) > 0
