"""Deterministic source content classifier separating instructional material from textbook exercises."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

from .provenance import SourceProvenance

if TYPE_CHECKING:
    from app.ingestion.doc_intelligence import HierarchicalDocument, SectionNode


class SourceContentType(str, Enum):
    THEORY = "THEORY"
    DEFINITION = "DEFINITION"
    THEOREM = "THEOREM"
    LAW = "LAW"
    FORMULA = "FORMULA"
    WORKED_EXAMPLE = "WORKED_EXAMPLE"
    IN_TEXT_QUESTION = "IN_TEXT_QUESTION"
    EXERCISE_QUESTION = "EXERCISE_QUESTION"
    END_OF_CHAPTER_QUESTION = "END_OF_CHAPTER_QUESTION"
    ANSWER_KEY = "ANSWER_KEY"
    TABLE = "TABLE"
    DIAGRAM_DESCRIPTION = "DIAGRAM_DESCRIPTION"
    OTHER = "OTHER"

    @property
    def is_excluded_assessment(self) -> bool:
        return self in {
            SourceContentType.IN_TEXT_QUESTION,
            SourceContentType.EXERCISE_QUESTION,
            SourceContentType.END_OF_CHAPTER_QUESTION,
            SourceContentType.ANSWER_KEY,
        }


@dataclass(frozen=True)
class ClassifiedSourceBlock:
    block_id: str
    content_type: SourceContentType
    text: str
    provenance: SourceProvenance
    confidence: float = 1.0


_END_OF_CHAPTER_HEADING_RE = re.compile(
    r"\b(end[- ]of[- ]chapter|chapter\s+review|review\s+questions|summary\s+questions|"
    r"back\s+exercises?|test\s+yourself|self[- ]assessment|chapter\s+exercises?|"
    r"additional\s+exercises?|exemplar\s+problems?)\b",
    re.IGNORECASE,
)
_EXERCISE_HEADING_RE = re.compile(
    r"\b(exercises?|practice\s+problems?|practice\s+questions|problem\s+set|"
    r"homework|worksheet|multiple\s+choice\s+questions?|mcqs?|short\s+answer\s+questions?|"
    r"long\s+answer\s+questions?|numerical\s+problems?)\b",
    re.IGNORECASE,
)
_INTEXT_HEADING_RE = re.compile(
    r"\b(in[- ]?text\s+questions?|check\s+your\s+progress|try\s+this|think\s+and\s+discuss|"
    r"quick\s+check|checkpoint\s+questions?|activity\s+questions?)\b",
    re.IGNORECASE,
)
_ANSWER_KEY_HEADING_RE = re.compile(
    r"\b(answer\s+key|answers?\s+to\s+exercises?|solutions?\s+to\s+exercises?|hints?\s+and\s+solutions?)\b",
    re.IGNORECASE,
)
_WORKED_EXAMPLE_RE = re.compile(
    r"(?:^|\n)\s*(?:worked\s+example|example\s+\d+(?:\.\d+)?|solved\s+example|illustration\s+\d+)\b",
    re.IGNORECASE,
)
_DEFINITION_RE = re.compile(r"\b(is\s+defined\s+as|definition\s*:|we\s+define\b)", re.IGNORECASE)
_THEOREM_RE = re.compile(r"\b(theorem\s*\d*|lemma\s*\d*|corollary\s*\d*|proposition\s*\d*)\b", re.IGNORECASE)
_LAW_RE = re.compile(r"\b(law\s+of\b|newton'?s\s+\w+\s+law|ohm'?s\s+law|boyle'?s\s+law|faraday'?s\s+law|conservation\s+of\b|principle\s+of\b)", re.IGNORECASE)
_DIAGRAM_RE = re.compile(r"\b(fig\.?\s*\d+(?:\.\d+)?|figure\s+\d+(?:\.\d+)?|diagram\s+shows|schematic\s+of)\b", re.IGNORECASE)
_QUESTION_ITEM_RE = re.compile(
    r"(?:^|\n)\s*(?:Q\.?\s*\d+|Question\s+\d+|\d{1,2}\s*[\.\)])\s+[^\n]{12,}\?",
    re.IGNORECASE,
)
_ANSWER_KEY_LINE_RE = re.compile(
    r"(?:^|\n)\s*(?:\d{1,2}\s*[\.\)]\s*[A-Da-d]\b|Q?\d{1,2}\s*[:\-]\s*(?:\([a-dA-D]\)|[A-Da-d]|\d+))",
)


def classify_text_block(
    *,
    title: str,
    text: str,
    equations_count: int = 0,
    tables_count: int = 0,
) -> tuple[SourceContentType, float]:
    """Classify a single section/block deterministically by heading and body signals."""
    combined_head = title.strip()
    body = text.strip()

    if _ANSWER_KEY_HEADING_RE.search(combined_head):
        return SourceContentType.ANSWER_KEY, 0.96
    if _END_OF_CHAPTER_HEADING_RE.search(combined_head):
        return SourceContentType.END_OF_CHAPTER_QUESTION, 0.95
    if _INTEXT_HEADING_RE.search(combined_head):
        return SourceContentType.IN_TEXT_QUESTION, 0.94
    if _EXERCISE_HEADING_RE.search(combined_head):
        return SourceContentType.EXERCISE_QUESTION, 0.94

    # Body-level answer key or question list heuristics
    answer_lines = len(_ANSWER_KEY_LINE_RE.findall(body))
    if answer_lines >= 3:
        return SourceContentType.ANSWER_KEY, 0.90

    q_items = len(_QUESTION_ITEM_RE.findall(body))
    if q_items >= 2 and not _WORKED_EXAMPLE_RE.search(body):
        return SourceContentType.EXERCISE_QUESTION, 0.88

    if _WORKED_EXAMPLE_RE.search(combined_head) or _WORKED_EXAMPLE_RE.search(body[:180]):
        return SourceContentType.WORKED_EXAMPLE, 0.90
    if tables_count > 0 and len(body) < 600:
        return SourceContentType.TABLE, 0.85
    if _THEOREM_RE.search(combined_head) or _THEOREM_RE.search(body[:180]):
        return SourceContentType.THEOREM, 0.88
    if _LAW_RE.search(combined_head) or _LAW_RE.search(body[:200]):
        return SourceContentType.LAW, 0.88
    if _DEFINITION_RE.search(body[:240]):
        return SourceContentType.DEFINITION, 0.85
    if equations_count > 0 and len(body) < 350:
        return SourceContentType.FORMULA, 0.82
    if _DIAGRAM_RE.search(combined_head) or (len(body) < 250 and _DIAGRAM_RE.search(body)):
        return SourceContentType.DIAGRAM_DESCRIPTION, 0.80
    if len(body) >= 40:
        return SourceContentType.THEORY, 0.80
    return SourceContentType.OTHER, 0.60


def classify_section_node(
    section: SectionNode,
    *,
    source_id: str,
    filename: str,
) -> ClassifiedSourceBlock:
    """Classify a HierarchicalDocument SectionNode into a ClassifiedSourceBlock."""
    prov = SourceProvenance(
        source_id=source_id,
        filename=filename,
        section_id=section.section_id,
        section_title=section.title,
        page_number=section.page_start,
        segment_id=section.segment_ids[0] if section.segment_ids else "",
        section_path=section.section_path,
    )
    ctype, conf = classify_text_block(
        title=section.title,
        text=section.body_text,
        equations_count=len(section.equations),
        tables_count=0,
    )
    return ClassifiedSourceBlock(
        block_id=f"{source_id}:{section.section_id}",
        content_type=ctype,
        text=section.body_text,
        provenance=prov,
        confidence=conf,
    )


def classify_hierarchical_document(hdoc: HierarchicalDocument) -> list[ClassifiedSourceBlock]:
    """Classify every section of a HierarchicalDocument."""
    return [
        classify_section_node(sec, source_id=hdoc.source_id, filename=hdoc.filename)
        for sec in hdoc.sections
    ]
