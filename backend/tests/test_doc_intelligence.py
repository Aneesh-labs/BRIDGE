"""Tests for HierarchicalDocument construction, section boundaries, equation preservation, and caching."""

from __future__ import annotations

from app.ingestion.doc_intelligence import build_hierarchical_document
from app.ulr.schema import (
    ULRConcept,
    ULRDefinition,
    ULRDocument,
    ULREquation,
    ULRExplanation,
    ULRSourceReference,
)


def test_hierarchical_document_preserves_sections_equations_and_caches() -> None:
    ref1 = ULRSourceReference(
        source_id="src-motion",
        filename="motion.pdf",
        page_number=1,
        section_path=("Chapter 4", "4.1 Kinematics"),
        segment_id="seg_1",
    )
    ref2 = ULRSourceReference(
        source_id="src-motion",
        filename="motion.pdf",
        page_number=2,
        section_path=("Chapter 4", "4.2 Dynamics"),
        segment_id="seg_2",
    )
    doc = ULRDocument(
        source_id="src-motion",
        concepts=(
            ULRConcept(id="c1", source_ref=ref1, extraction_method="pymupdf", title="4.1 Kinematics"),
            ULRConcept(id="c2", source_ref=ref2, extraction_method="pymupdf", title="4.2 Dynamics"),
        ),
        definitions=(
            ULRDefinition(
                id="d1",
                source_ref=ref1,
                extraction_method="pymupdf",
                term="Velocity",
                statement="Rate of change of displacement with respect to time.",
            ),
        ),
        equations=(
            ULREquation(
                id="eq1",
                source_ref=ref2,
                extraction_method="pymupdf",
                expression="F = m * a",
                context="Newton's Second Law",
            ),
        ),
        explanations=(
            ULRExplanation(
                id="ex1",
                source_ref=ref1,
                extraction_method="pymupdf",
                topic="4.1 Kinematics",
                body="Displacement is a vector quantity. Speed is scalar.",
            ),
            ULRExplanation(
                id="ex2",
                source_ref=ref2,
                extraction_method="pymupdf",
                topic="4.2 Dynamics",
                body="Net force produces acceleration proportional to mass.",
            ),
        ),
    )

    h1 = build_hierarchical_document(doc)
    h2 = build_hierarchical_document(doc)

    assert h1 is h2
    assert h1.total_pages == 2
    assert len(h1.sections) == 2
    assert h1.sections[0].title == "4.1 Kinematics"
    assert h1.sections[0].page_start == 1
    assert h1.sections[1].title == "4.2 Dynamics"
    assert h1.sections[1].page_start == 2
    assert any("F = m * a" in eq for eq in h1.all_equations)
    assert any("Velocity:" in d for d in h1.all_definitions)
