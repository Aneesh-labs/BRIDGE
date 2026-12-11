"""Deterministic ULR construction from segmented document content."""

from __future__ import annotations

import re

from ..ingestion.segmentation import Segment
from .schema import (
    ULRAnswer,
    ULRConcept,
    ULRDefinition,
    ULRDiagram,
    ULRDocument,
    ULREquation,
    ULRExample,
    ULRExplanation,
    ULRQuestion,
    ULRRelationship,
    ULRSourceReference,
    ULRTable,
)

_DEF_RE = re.compile(r"^(?:Definition:\s*)?([A-Z][A-Za-z0-9\s\-]{1,60})\s+is defined as\s+(.+)", re.IGNORECASE | re.DOTALL)
_EQ_RE = re.compile(r"(\$\$[^$]+\$\$|[A-Za-z0-9_]+\s*=\s*[^=\n]{2,})")


def build_ulr_from_segments(
    segments: tuple[Segment, ...],
    *,
    source_id: str,
    extraction_method: str,
) -> ULRDocument:
    """Deterministically construct a ULRDocument from ordered Segments."""
    concepts: list[ULRConcept] = []
    definitions: list[ULRDefinition] = []
    explanations: list[ULRExplanation] = []
    equations: list[ULREquation] = []
    examples: list[ULRExample] = []
    questions: list[ULRQuestion] = []
    answers: list[ULRAnswer] = []
    tables: list[ULRTable] = []
    diagrams: list[ULRDiagram] = []
    relationships: list[ULRRelationship] = []

    last_concept_id: str | None = None
    last_question_id: str | None = None

    for seg in segments:
        sref = ULRSourceReference(
            source_id=seg.source_id,
            filename=seg.filename,
            page_number=seg.page_number,
            section_path=seg.section_path,
            segment_id=seg.segment_id,
        )

        if seg.kind == "heading":
            cid = f"ulr_concept_{seg.order_index}"
            concepts.append(
                ULRConcept(
                    id=cid,
                    title=seg.text,
                    source_ref=sref,
                    extraction_method=extraction_method,
                    confidence=None,
                    validation_status="valid",
                )
            )
            if last_concept_id is not None:
                relationships.append(
                    ULRRelationship(
                        id=f"ulr_rel_{seg.order_index}",
                        relationship_type="related_concept",
                        source_object_id=last_concept_id,
                        target_object_id=cid,
                        source_ref=sref,
                        extraction_method=extraction_method,
                        confidence=None,
                    )
                )
            last_concept_id = cid
            continue

        if seg.kind == "table":
            tables.append(
                ULRTable(
                    id=f"ulr_table_{seg.order_index}",
                    raw_rows=tuple(seg.text.splitlines()),
                    source_ref=sref,
                    extraction_method=extraction_method,
                    confidence=None,
                    validation_status="valid",
                )
            )
            continue

        if seg.kind == "image_ocr":
            diagrams.append(
                ULRDiagram(
                    id=f"ulr_diagram_{seg.order_index}",
                    caption=seg.filename,
                    ocr_text=seg.text,
                    source_ref=sref,
                    extraction_method=extraction_method,
                    confidence=None,
                    validation_status="valid",
                )
            )
            continue

        # Paragraph heuristics (deterministic, never fabricating relationships)
        def_match = _DEF_RE.match(seg.text)
        if def_match:
            definitions.append(
                ULRDefinition(
                    id=f"ulr_def_{seg.order_index}",
                    term=def_match.group(1).strip(),
                    statement=def_match.group(2).strip(),
                    source_ref=sref,
                    extraction_method=extraction_method,
                    confidence=None,
                    validation_status="valid",
                )
            )
        elif seg.text.lower().startswith("example:"):
            examples.append(
                ULRExample(
                    id=f"ulr_ex_{seg.order_index}",
                    title=seg.section_path[-1] if seg.section_path else "Example",
                    body=seg.text[len("example:") :].strip(),
                    source_ref=sref,
                    extraction_method=extraction_method,
                    confidence=None,
                    validation_status="valid",
                )
            )
        elif seg.text.lower().startswith("q:") or seg.text.strip().endswith("?"):
            qid = f"ulr_q_{seg.order_index}"
            questions.append(
                ULRQuestion(
                    id=qid,
                    prompt=seg.text,
                    source_ref=sref,
                    extraction_method=extraction_method,
                    confidence=None,
                    validation_status="valid",
                )
            )
            last_question_id = qid
        elif seg.text.lower().startswith("a:") and last_question_id is not None:
            answers.append(
                ULRAnswer(
                    id=f"ulr_ans_{seg.order_index}",
                    question_id=last_question_id,
                    body=seg.text[len("a:") :].strip(),
                    source_ref=sref,
                    extraction_method=extraction_method,
                    confidence=None,
                    validation_status="valid",
                )
            )
        else:
            explanations.append(
                ULRExplanation(
                    id=f"ulr_exp_{seg.order_index}",
                    topic=seg.section_path[-1] if seg.section_path else seg.filename,
                    body=seg.text,
                    source_ref=sref,
                    extraction_method=extraction_method,
                    confidence=None,
                    validation_status="valid",
                )
            )

        for eq_idx, eq_match in enumerate(_EQ_RE.finditer(seg.text)):
            equations.append(
                ULREquation(
                    id=f"ulr_eq_{seg.order_index}_{eq_idx}",
                    expression=eq_match.group(1).strip(),
                    context=seg.text[:120],
                    source_ref=sref,
                    extraction_method=extraction_method,
                    confidence=None,
                    validation_status="valid",
                )
            )

    return ULRDocument(
        source_id=source_id,
        concepts=tuple(concepts),
        definitions=tuple(definitions),
        explanations=tuple(explanations),
        equations=tuple(equations),
        examples=tuple(examples),
        questions=tuple(questions),
        answers=tuple(answers),
        tables=tuple(tables),
        diagrams=tuple(diagrams),
        relationships=tuple(relationships),
    )
