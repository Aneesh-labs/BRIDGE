"""Unit 3 tests for subject detection, concept allocation, 18 archetypes, and blueprint planning."""

from __future__ import annotations

from app.assessment.domain import DifficultyBand, QuestionArchetype, SubjectDomain
from app.assessment.planning import build_assessment_blueprint
from app.assessment.source import build_exercise_inventory
from app.ingestion.doc_intelligence import HierarchicalDocument, SectionNode


def _make_sample_hdoc(filename: str, sections_data: list[tuple[str, str]]) -> HierarchicalDocument:
    sections = tuple(
        SectionNode(
            section_id=f"sec_{i}",
            title=title,
            level=1,
            page_start=i,
            page_end=i,
            section_path=(title,),
            body_text=body,
            equations=(),
            definitions=(),
            segment_ids=(f"seg_{i}",),
        )
        for i, (title, body) in enumerate(sections_data, start=1)
    )
    return HierarchicalDocument(
        source_id="src_bp",
        filename=filename,
        content_hash="hash_bp",
        total_pages=len(sections_data),
        outline=tuple(t for t, _ in sections_data),
        sections=sections,
        all_equations=(),
        all_definitions=(),
    )


def test_blueprint_generates_1_4x_candidate_pool_and_diverse_archetypes() -> None:
    assert len(QuestionArchetype) == 18
    hdoc = _make_sample_hdoc(
        "Ch5_Chemistry_Mixtures.pdf",
        [
            ("5.1 Homogeneous Mixtures", "Solutions have uniform composition. Solute dissolves in solvent."),
            ("5.2 Concentration", "Molarity and mass by mass percentage measure solute concentration."),
            ("5.3 Fractional Distillation", "Separates miscible liquids with boiling point difference under 25 K."),
            ("5.4 Chromatography", "Separates solutes based on differential partitioning in mobile and stationary phases."),
        ],
    )
    inv = build_exercise_inventory(hdoc)
    bp = build_assessment_blueprint(
        inventory=inv,
        knowledge_content={
            "concepts": [
                {"title": "Homogeneous Mixtures"},
                {"title": "Concentration"},
                {"title": "Fractional Distillation"},
                {"title": "Chromatography"},
                {"title": "Solubility"},
                {"title": "Crystallization"},
            ]
        },
        target_final_count=50,
        overgeneration_factor=1.4,
        batch_size=6,
    )
    assert bp.subject_domain == SubjectDomain.CHEMISTRY
    assert bp.candidate_pool_target == 70
    assert len(bp.slots) == 70
    assert 4 <= bp.batch_size <= 8
    assert bp.difficulty_distribution.get(DifficultyBand.MEDIUM.value, 0) > 0
    assert bp.difficulty_distribution.get(DifficultyBand.HARD.value, 0) > 0
    assert bp.difficulty_distribution.get(DifficultyBand.VERY_CHALLENGING.value, 0) > 0
    distinct_archetypes = {s.archetype for s in bp.slots}
    assert len(distinct_archetypes) >= 4
    # Concept quotas prevent one concept from dominating all 70 slots
    assert max(bp.concept_quotas.values()) <= 15


def test_math_domain_detection_and_general_fallback() -> None:
    math_hdoc = _make_sample_hdoc(
        "Number_Systems.pdf",
        [
            ("Irrational Numbers", "Prove sqrt(2) is irrational using prime factorization and perfect square properties."),
            ("Quadratic Polynomials", "Find roots of quadratic equations and check discriminant."),
        ],
    )
    bp_math = build_assessment_blueprint(inventory=build_exercise_inventory(math_hdoc), target_final_count=20)
    assert bp_math.subject_domain == SubjectDomain.MATHEMATICS

    gen_hdoc = _make_sample_hdoc(
        "Study_Guide.pdf",
        [
            ("Overview", "General study notes covering time management and note-taking habits."),
        ],
    )
    bp_gen = build_assessment_blueprint(inventory=build_exercise_inventory(gen_hdoc), target_final_count=10)
    assert bp_gen.subject_domain == SubjectDomain.GENERAL
