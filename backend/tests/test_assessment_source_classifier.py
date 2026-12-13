"""Unit 2 tests for source content classification and exercise exclusion inventory."""

from __future__ import annotations

from app.assessment.source import (
    SourceContentType,
    build_exercise_inventory,
    classify_text_block,
)
from app.ingestion.doc_intelligence import HierarchicalDocument, SectionNode


def test_classify_text_block_distinguishes_theory_examples_and_exercises() -> None:
    assert classify_text_block(title="5.2 Concentration of a Solution", text="A solution is a homogeneous mixture of two or more substances.")[0] == SourceContentType.THEORY
    assert classify_text_block(title="Worked Example 5.1", text="Worked Example 5.1: A solution contains 40 g of common salt in 320 g of water.")[0] == SourceContentType.WORKED_EXAMPLE
    assert classify_text_block(title="Check Your Progress", text="1. What is a saturated solution?\n2. How does temperature affect solubility?")[0] == SourceContentType.IN_TEXT_QUESTION
    assert classify_text_block(title="Chapter Review Exercises", text="1. Differentiate between homogeneous and heterogeneous mixtures.\n2. Calculate the mass percentage.")[0] == SourceContentType.END_OF_CHAPTER_QUESTION
    assert classify_text_block(title="Answer Key", text="1. (a)\n2. (c)\n3. (b)")[0] == SourceContentType.ANSWER_KEY


def test_build_exercise_inventory_excludes_backside_and_intext_questions() -> None:
    hdoc = HierarchicalDocument(
        source_id="src_1",
        filename="Ch5_Mixtures.pdf",
        content_hash="abc123",
        total_pages=10,
        outline=("5.1 Mixtures", "Worked Example 5.1", "In-Text Questions", "End-of-Chapter Exercises", "Answer Key"),
        sections=(
            SectionNode(
                section_id="sec_1",
                title="5.1 Mixtures",
                level=1,
                page_start=1,
                page_end=3,
                section_path=("5.1 Mixtures",),
                body_text="A mixture contains more than one substance mixed in any proportion. Solutions are homogeneous.",
                equations=("Mass % = (Mass of solute / Mass of solution) * 100",),
                definitions=("Solution: A homogeneous mixture of two or more substances.",),
                segment_ids=("seg_1",),
            ),
            SectionNode(
                section_id="sec_2",
                title="Worked Example 5.1",
                level=2,
                page_start=4,
                page_end=4,
                section_path=("5.1 Mixtures", "Worked Example 5.1"),
                body_text="Example 5.1: Dissolve 10 g salt in 90 g water. Find mass percentage.",
                equations=(),
                definitions=(),
                segment_ids=("seg_2",),
            ),
            SectionNode(
                section_id="sec_3",
                title="In-Text Questions",
                level=2,
                page_start=5,
                page_end=5,
                section_path=("In-Text Questions",),
                body_text="1. Why is air considered a mixture?\n2. What is meant by a pure substance?",
                equations=(),
                definitions=(),
                segment_ids=("seg_3",),
            ),
            SectionNode(
                section_id="sec_4",
                title="End-of-Chapter Exercises",
                level=1,
                page_start=8,
                page_end=9,
                section_path=("End-of-Chapter Exercises",),
                body_text="1. Explain fractional distillation with an example.\n2. Classify brass and milk as homogeneous or heterogeneous.",
                equations=(),
                definitions=(),
                segment_ids=("seg_4",),
            ),
            SectionNode(
                section_id="sec_5",
                title="Answer Key",
                level=1,
                page_start=10,
                page_end=10,
                section_path=("Answer Key",),
                body_text="1. (b)\n2. (a)\n3. (d)",
                equations=(),
                definitions=(),
                segment_ids=("seg_5",),
            ),
        ),
        all_equations=("Mass % = (Mass of solute / Mass of solution) * 100",),
        all_definitions=("Solution: A homogeneous mixture of two or more substances.",),
    )

    inv = build_exercise_inventory(hdoc)
    assert len(inv.instructional_blocks) == 2
    assert len(inv.excluded_blocks) == 3
    assert len(inv.excluded_questions) >= 5

    ctx = inv.to_filtered_context_dict(hdoc)
    section_titles = [s["title"] for s in ctx["sections"]]
    assert "5.1 Mixtures" in section_titles
    assert "Worked Example 5.1" in section_titles
    assert "End-of-Chapter Exercises" not in section_titles
    assert "Answer Key" not in section_titles
    assert ctx["excluded_exercise_count"] == len(inv.excluded_questions)
