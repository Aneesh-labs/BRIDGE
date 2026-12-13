"""Unit 8 end-to-end tests for AssessmentEngineService (filtering defects, honest shortfall, stable IDs)."""

from __future__ import annotations

from typing import Any

import pytest

from app.ingestion.doc_intelligence import HierarchicalDocument, SectionNode
from app.services.assessment_engine import AssessmentEngineService
from tests.fixtures.assessment_defects import (
    CASE_A_DUPLICATE_CONCEPT_PAIR,
    CASE_B_NEAR_DUPLICATE_PAIR,
    CASE_C_PERFECT_SQUARE_DEFECT,
    CASE_C_VALID_MATH_QUESTION,
)


@pytest.mark.anyio
async def test_assessment_engine_filters_defects_and_reports_shortfall_honestly() -> None:
    hdoc = HierarchicalDocument(
        source_id="src_e2e",
        filename="Ch1_Algebra_Mix.pdf",
        content_hash="hash_e2e",
        total_pages=5,
        outline=("1.1 Perfect Squares", "1.2 Mixtures", "End-of-Chapter Exercises"),
        sections=(
            SectionNode(
                section_id="sec_1",
                title="1.1 Perfect Squares",
                level=1,
                page_start=1,
                page_end=2,
                section_path=("1.1 Perfect Squares",),
                body_text="A perfect square n has an integer square root sqrt(n).",
                equations=("n = k^2",),
                definitions=(),
                segment_ids=("seg_1",),
            ),
            SectionNode(
                section_id="sec_2",
                title="1.2 Mixtures",
                level=1,
                page_start=3,
                page_end=4,
                section_path=("1.2 Mixtures",),
                body_text="Mass percentage equals mass of solute divided by mass of solution times 100.",
                equations=(),
                definitions=(),
                segment_ids=("seg_2",),
            ),
            SectionNode(
                section_id="sec_3",
                title="End-of-Chapter Exercises",
                level=1,
                page_start=5,
                page_end=5,
                section_path=("End-of-Chapter Exercises",),
                body_text="1. Why is air a mixture?\n2. Calculate sqrt(25).",
                equations=(),
                definitions=(),
                segment_ids=("seg_3",),
            ),
        ),
        all_equations=("n = k^2",),
        all_definitions=(),
    )

    async def fake_caller(op: str, task_input: dict[str, Any]) -> tuple[dict[str, Any], str]:
        assert op == "CURATE_QUIZ_BATCH"
        b_idx = task_input["batch_index"]
        if b_idx == 1:
            return (
                {
                    "batch_index": 1,
                    "questions": [
                        CASE_A_DUPLICATE_CONCEPT_PAIR[0],
                        CASE_A_DUPLICATE_CONCEPT_PAIR[1],  # duplicate -> rejected
                        CASE_B_NEAR_DUPLICATE_PAIR[0],
                        CASE_B_NEAR_DUPLICATE_PAIR[1],  # duplicate -> rejected
                        CASE_C_PERFECT_SQUARE_DEFECT,   # math + option defect -> rejected
                        CASE_C_VALID_MATH_QUESTION,     # valid -> accepted
                    ],
                },
                "fake-model",
            )
        return ({"batch_index": b_idx, "questions": []}, "fake-model")

    engine = AssessmentEngineService(fake_caller)
    res = await engine.build_question_bank(
        hdoc=hdoc,
        target_count=10,
        overgeneration_factor=1.3,
        batch_size=6,
    )
    # Out of 6 candidates: 3 are valid & original (Q3, Q13, valid math), 3 are rejected (Q18, Q14, Case C defect)
    assert res.question_count == 3
    assert res.rejected_count == 3
    assert res.insufficient_valid_count is True
    assert "Only 3 of 10" in res.shortfall_reason
    assert res.excluded_exercise_count >= 2
    assert [q["q_id"] for q in res.questions] == ["Q_01", "Q_02", "Q_03"]
    assert [q["a_id"] for q in res.questions] == ["A_01", "A_02", "A_03"]
    assert all(q["correct_answer"] in q["options"] for q in res.questions)
