"""Unit 5 tests for Global Originality & Deduplication Engine (Cases A, B, exercises, negative tests)."""

from __future__ import annotations

from app.assessment.domain.models import CandidateQuestion
from app.assessment.originality import OriginalityEngine
from tests.fixtures.assessment_defects import (
    CASE_A_DUPLICATE_CONCEPT_PAIR,
    CASE_B_NEAR_DUPLICATE_PAIR,
)


def _to_candidate(raw: dict, cid: str) -> CandidateQuestion:
    return CandidateQuestion(
        candidate_id=cid,
        batch_index=1,
        prompt=raw["prompt"],
        options=list(raw["options"]),
        correct_answer=raw["correct_answer"],
        concept=raw["concept"],
        explanation=raw["explanation"],
        source_ref=raw["source_ref"],
    )


def test_originality_engine_catches_case_a_and_case_b() -> None:
    engine = OriginalityEngine()
    q3, q18 = CASE_A_DUPLICATE_CONCEPT_PAIR
    c3 = _to_candidate(q3, "cand_3")
    c18 = _to_candidate(q18, "cand_18")

    res3 = engine.check_candidate(c3)
    assert res3.is_original is True
    engine.register_accepted(c3.candidate_id, c3.prompt, c3.concept, c3.correct_answer)

    res18 = engine.check_candidate(c18)
    assert res18.is_original is False
    assert res18.duplicate_of == "cand_3"
    assert res18.match_type in {"structural", "lexical", "semantic"}

    q13, q14 = CASE_B_NEAR_DUPLICATE_PAIR
    c13 = _to_candidate(q13, "cand_13")
    c14 = _to_candidate(q14, "cand_14")
    assert engine.check_candidate(c13).is_original is True
    engine.register_accepted(c13.candidate_id, c13.prompt, c13.concept, c13.correct_answer)

    res14 = engine.check_candidate(c14)
    assert res14.is_original is False
    assert res14.duplicate_of == "cand_13"


def test_originality_engine_catches_copied_textbook_exercise_and_allows_distinct_questions() -> None:
    engine = OriginalityEngine()
    engine.register_excluded_exercises(
        ["Explain why fractional distillation is used to separate acetone and water."]
    )

    copied = CandidateQuestion(
        candidate_id="cand_ex",
        batch_index=1,
        prompt="Why is fractional distillation used to separate a mixture of acetone and water?",
        options=["Boiling points differ by < 25 K", "Different densities", "Insoluble solids", "Magnetic property"],
        correct_answer="Boiling points differ by < 25 K",
        concept="Fractional Distillation",
        explanation="Acetone and water are miscible liquids with close boiling points.",
        source_ref="Ch 5",
    )
    res_ex = engine.check_candidate(copied)
    assert res_ex.is_original is False
    assert res_ex.match_type == "textbook_exercise"

    distinct = CandidateQuestion(
        candidate_id="cand_ok",
        batch_index=1,
        prompt="During paper chromatography of two dyes, why does the dye with higher solubility in the mobile phase travel farther up the strip?",
        options=[
            "It partitions more strongly into the moving solvent than onto the stationary paper.",
            "It has a higher molar mass and stronger gravitational pull.",
            "It reacts covalently with cellulose fibers.",
            "It evaporates faster at the baseline.",
        ],
        correct_answer="It partitions more strongly into the moving solvent than onto the stationary paper.",
        concept="Chromatography",
        explanation="Higher mobile-phase affinity increases the Rf value.",
        source_ref="Ch 5",
    )
    engine.register_accepted("cand_prev", "What happens when a saturated solution is cooled slowly without disturbance?", "Solubility", "Crystallization occurs")
    res_ok = engine.check_candidate(distinct)
    assert res_ok.is_original is True
