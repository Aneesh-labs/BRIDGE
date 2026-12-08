"""Tests for real PDF, DOCX, Markdown/TXT, Image extractors, segmentation, and ULR."""

from __future__ import annotations

import io

import docx
import fitz
import pytest
from PIL import Image

from app.core.exceptions import AppException
from app.ingestion.extractors import (
    DOCXExtractor,
    ImageExtractor,
    PDFExtractor,
    TextMarkdownExtractor,
)
from app.ingestion.segmentation import segment_blocks
from app.ulr.builder import build_ulr_from_segments
from app.ulr.schema import ULRConcept, ULRDocument, ULRRelationship, ULRSourceReference
from app.ulr.validator import validate_ulr_document


def test_real_pdf_extraction_and_ulr_provenance() -> None:
    pdf_doc = fitz.open()
    p1 = pdf_doc.new_page()
    p1.insert_text((72, 72), "Entropy is defined as a measure of disorder.\n\nS = k * ln(W)")
    p2 = pdf_doc.new_page()
    p2.insert_text((72, 72), "Example: Ideal gas expansion.")
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()

    res = PDFExtractor().extract(pdf_bytes, filename="thermo.pdf")
    assert len(res.blocks) >= 2
    assert res.blocks[0].page_number == 1
    assert res.blocks[-1].page_number == 2

    segs = segment_blocks(res.blocks, source_id="src_1", filename="thermo.pdf")
    ulr = build_ulr_from_segments(segs, source_id="src_1", extraction_method=res.extractor_name)
    validate_ulr_document(ulr)
    assert len(ulr.definitions) == 1
    assert len(ulr.equations) >= 1
    assert len(ulr.examples) == 1
    assert ulr.definitions[0].confidence is None
    assert ulr.definitions[0].source_ref.page_number == 1


def test_real_docx_extraction_headings_and_tables() -> None:
    doc = docx.Document()
    doc.add_heading("Newton Laws", level=1)
    doc.add_paragraph("F = m * a")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Quantity"
    table.cell(0, 1).text = "Unit"
    table.cell(1, 0).text = "Force"
    table.cell(1, 1).text = "N"
    buf = io.BytesIO()
    doc.save(buf)

    res = DOCXExtractor().extract(buf.getvalue(), filename="newton.docx")
    assert [b.kind for b in res.blocks] == ["heading", "paragraph", "table"]
    segs = segment_blocks(res.blocks, source_id="src_2", filename="newton.docx")
    ulr = build_ulr_from_segments(segs, source_id="src_2", extraction_method=res.extractor_name)
    validate_ulr_document(ulr)
    assert len(ulr.concepts) == 1
    assert len(ulr.tables) == 1


def test_markdown_extraction_and_large_segmentation() -> None:
    md = b"# Thermodynamics\n\nQ: What is entropy?\n\nA: A state function.\n\n" + (b"x" * 2000)
    res = TextMarkdownExtractor().extract(md, filename="notes.md")
    segs = segment_blocks(res.blocks, source_id="src_3", filename="notes.md", max_chars=500)
    assert len(segs) >= 7
    ulr = build_ulr_from_segments(segs, source_id="src_3", extraction_method=res.extractor_name)
    validate_ulr_document(ulr)
    assert len(ulr.concepts) == 1
    assert len(ulr.questions) == 1
    assert len(ulr.answers) == 1


def test_real_image_validation_and_corrupt_rejection() -> None:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color="white").save(buf, format="PNG")
    res = ImageExtractor().extract(buf.getvalue(), filename="diagram.png")
    # Either OCR is available or it reports ocr_available=False honestly
    assert isinstance(res.ocr_available, bool)

    with pytest.raises(AppException):
        ImageExtractor().extract(b"corrupt-png-bytes", filename="bad.png")


def test_ulr_validator_rejects_broken_relationships_and_bad_version() -> None:
    sref = ULRSourceReference(source_id="s1", filename="f.txt", segment_id="seg_0")
    bad_rel = ULRDocument(
        source_id="s1",
        concepts=(ULRConcept(id="c1", title="C1", source_ref=sref, extraction_method="test"),),
        relationships=(
            ULRRelationship(
                id="r1",
                relationship_type="prerequisite",
                source_object_id="c1",
                target_object_id="missing_c2",
                source_ref=sref,
                extraction_method="test",
            ),
        ),
    )
    with pytest.raises(AppException) as exc:
        validate_ulr_document(bad_rel)
    assert exc.value.error_code == "BROKEN_ULR_RELATIONSHIP"

    bad_ver = ULRDocument(schema_version="9.9.9", source_id="s1")
    with pytest.raises(AppException) as exc_v:
        validate_ulr_document(bad_ver)
    assert exc_v.value.error_code == "INVALID_ULR_VERSION"
