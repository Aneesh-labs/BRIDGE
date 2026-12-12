"""Hierarchical document-first intelligence representation built from ULR or Segments."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from ..ulr.schema import ULRDocument

_HEADING_LINE_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+[A-Z][^\n]{2,90}|(?:Chapter|Section|Unit|Module)\s+\d+[:.\-\s]+[^\n]{2,90}|[A-Z][A-Z0-9\s\-]{4,60})$"
)
_INLINE_DEF_RE = re.compile(
    r"(?:^|\n)\s*([A-Z][A-Za-z0-9\s\-]{1,50})\s*(?::|—|-|is defined as|refers to|means)\s+([^\n]{15,300})"
)
_INLINE_EQ_RE = re.compile(
    r"(\$\$[^$]+\$\$|\$[^$\n]{2,80}\$|(?:[A-Za-z_\\][A-Za-z0-9_{}^\\]*\s*=\s*[^=\n;]{2,80}))"
)


@dataclass(frozen=True)
class SectionNode:
    section_id: str
    title: str
    level: int
    page_start: int | None
    page_end: int | None
    section_path: tuple[str, ...]
    body_text: str
    equations: tuple[str, ...]
    definitions: tuple[str, ...]
    segment_ids: tuple[str, ...]

    @property
    def char_count(self) -> int:
        return len(self.body_text)

    def to_prompt_dict(self, *, max_body_chars: int = 4500) -> dict[str, object]:
        return {
            "section_id": self.section_id,
            "title": self.title,
            "level": self.level,
            "page_start": self.page_start,
            "page_end": self.page_end,
            "section_path": list(self.section_path),
            "equations": list(self.equations),
            "definitions": list(self.definitions),
            "segment_ids": list(self.segment_ids),
            "body_text": self.body_text[:max_body_chars],
        }


@dataclass(frozen=True)
class HierarchicalDocument:
    source_id: str
    filename: str
    content_hash: str
    total_pages: int
    outline: tuple[str, ...]
    sections: tuple[SectionNode, ...]
    all_equations: tuple[str, ...]
    all_definitions: tuple[str, ...]

    def to_shared_context_dict(self, *, max_sections: int = 12, max_chars_per_section: int = 1200) -> dict[str, object]:
        return {
            "source_id": self.source_id,
            "filename": self.filename,
            "total_pages": self.total_pages,
            "outline": list(self.outline),
            "key_equations": list(self.all_equations[:25]),
            "key_definitions": list(self.all_definitions[:25]),
            "sections": [
                s.to_prompt_dict(max_body_chars=max_chars_per_section)
                for s in self.sections[:max_sections]
            ],
        }


def _collect_ordered_entries(doc: ULRDocument) -> list[tuple[int, str, str, int | None, tuple[str, ...], str]]:
    """Return ordered (order_key, kind, text, page_number, section_path, segment_id) tuples."""
    entries: list[tuple[int, str, str, int | None, tuple[str, ...], str]] = []

    def _order_num(seg_id: str, fallback: int) -> int:
        m = re.search(r"(\d+)$", seg_id)
        return int(m.group(1)) if m else fallback

    idx = 0
    for c in doc.concepts:
        idx += 1
        entries.append((_order_num(c.source_ref.segment_id, idx), "heading", c.title, c.source_ref.page_number, c.source_ref.section_path, c.source_ref.segment_id))
    for d in doc.definitions:
        idx += 1
        entries.append((_order_num(d.source_ref.segment_id, idx), "definition", f"{d.term}: {d.statement}", d.source_ref.page_number, d.source_ref.section_path, d.source_ref.segment_id))
    for eq in doc.equations:
        idx += 1
        txt = f"{eq.expression} ({eq.context})" if eq.context else eq.expression
        entries.append((_order_num(eq.source_ref.segment_id, idx), "equation", txt, eq.source_ref.page_number, eq.source_ref.section_path, eq.source_ref.segment_id))
    for ex in doc.explanations:
        idx += 1
        entries.append((_order_num(ex.source_ref.segment_id, idx), "explanation", ex.body, ex.source_ref.page_number, ex.source_ref.section_path, ex.source_ref.segment_id))
    for eg in doc.examples:
        idx += 1
        entries.append((_order_num(eg.source_ref.segment_id, idx), "example", f"Example ({eg.title}): {eg.body}", eg.source_ref.page_number, eg.source_ref.section_path, eg.source_ref.segment_id))
    for tbl in doc.tables:
        idx += 1
        entries.append((_order_num(tbl.source_ref.segment_id, idx), "table", "\n".join(tbl.raw_rows), tbl.source_ref.page_number, tbl.source_ref.section_path, tbl.source_ref.segment_id))

    entries.sort(key=lambda item: (item[3] if item[3] is not None else 0, item[0]))
    return entries


_DOC_CACHE: dict[tuple[str, str], HierarchicalDocument] = {}


def build_hierarchical_document(doc: ULRDocument) -> HierarchicalDocument:
    """Build (or retrieve cached) HierarchicalDocument preserving sections, pages, and equations."""
    raw_sig = f"{doc.source_id}:{len(doc.concepts)}:{len(doc.explanations)}:{len(doc.equations)}:{len(doc.definitions)}"
    content_hash = hashlib.sha256(raw_sig.encode("utf-8")).hexdigest()[:16]
    cache_key = (doc.source_id, content_hash)
    if cache_key in _DOC_CACHE:
        return _DOC_CACHE[cache_key]

    entries = _collect_ordered_entries(doc)
    filename = "document"
    if entries:
        for collection in (doc.concepts, doc.explanations, doc.definitions, doc.equations):
            if collection:
                filename = collection[0].source_ref.filename
                break

    max_page = max((e[3] for e in entries if e[3] is not None), default=1)

    # Group into sections using headings, section_path, or detected heading lines
    sections_raw: list[dict[str, object]] = []
    current: dict[str, object] | None = None

    def _start_section(title: str, level: int, page: int | None, path: tuple[str, ...]) -> dict[str, object]:
        return {
            "title": title.strip(),
            "level": level,
            "page_start": page,
            "page_end": page,
            "section_path": path or (title.strip(),),
            "lines": [],
            "equations": [],
            "definitions": [],
            "segment_ids": [],
        }

    for _ord, kind, text, page, spath, seg_id in entries:
        # Split multi-line explanation blocks so embedded headings (e.g. "4.1 Kinematics\n...") start new sections
        sub_items: list[tuple[str, str]]
        if kind == "explanation" and "\n" in text:
            sub_items = []
            buf: list[str] = []
            for raw_line in text.splitlines():
                stripped = raw_line.strip()
                if stripped and len(stripped) < 95 and _HEADING_LINE_RE.match(stripped):
                    if buf:
                        sub_items.append(("explanation", "\n".join(buf)))
                        buf = []
                    sub_items.append(("heading", stripped))
                else:
                    buf.append(raw_line)
            if buf:
                sub_items.append(("explanation", "\n".join(buf)))
        else:
            is_single_heading = kind == "heading" or (
                kind == "explanation" and len(text) < 95 and bool(_HEADING_LINE_RE.match(text.strip()))
            )
            sub_items = [("heading" if is_single_heading else kind, text)]

        for sub_kind, sub_text in sub_items:
            if sub_kind == "heading":
                if current is not None and (current["lines"] or current["equations"] or current["definitions"]):  # type: ignore[truthy-bool]
                    sections_raw.append(current)
                level = max(1, len(spath)) if spath else 1
                current = _start_section(sub_text, level, page, spath)
                cast_segs: list[str] = current["segment_ids"]  # type: ignore[assignment]
                if seg_id not in cast_segs:
                    cast_segs.append(seg_id)
                continue

            if current is None:
                fallback_title = spath[-1] if spath else (f"Page {page}" if page else "Overview")
                current = _start_section(fallback_title, 1, page, spath)

            if page is not None:
                if current["page_start"] is None or page < int(current["page_start"]):  # type: ignore[arg-type]
                    current["page_start"] = page
                if current["page_end"] is None or page > int(current["page_end"]):  # type: ignore[arg-type]
                    current["page_end"] = page

            lines: list[str] = current["lines"]  # type: ignore[assignment]
            eqs: list[str] = current["equations"]  # type: ignore[assignment]
            defs: list[str] = current["definitions"]  # type: ignore[assignment]
            segs: list[str] = current["segment_ids"]  # type: ignore[assignment]

            if seg_id not in segs:
                segs.append(seg_id)
            if sub_kind == "equation" and sub_text not in eqs:
                eqs.append(sub_text)
            elif sub_kind == "definition" and sub_text not in defs:
                defs.append(sub_text)
            else:
                lines.append(sub_text)
                for m in _INLINE_EQ_RE.findall(sub_text):
                    cleaned_eq = m.strip()
                    if cleaned_eq not in eqs and len(eqs) < 20:
                        eqs.append(cleaned_eq)
                for term, stmt in _INLINE_DEF_RE.findall(sub_text):
                    d_str = f"{term.strip()}: {stmt.strip()}"
                    if d_str not in defs and len(defs) < 20:
                        defs.append(d_str)

    if current is not None:
        sections_raw.append(current)

    if not sections_raw:
        sections_raw.append(_start_section("Document Overview", 1, 1, ("Document Overview",)))

    # Merge tiny consecutive sections (<180 chars) if there are many fragments to prevent over-fragmentation
    merged_sections: list[SectionNode] = []
    for idx, raw in enumerate(sections_raw, start=1):
        body = "\n\n".join(raw["lines"]).strip()  # type: ignore[arg-type]
        eqs_tuple = tuple(raw["equations"])  # type: ignore[arg-type]
        defs_tuple = tuple(raw["definitions"])  # type: ignore[arg-type]
        if not body and eqs_tuple:
            body = "\n".join(eqs_tuple)
        merged_sections.append(
            SectionNode(
                section_id=f"sec_{idx}",
                title=str(raw["title"]),
                level=int(raw["level"]),  # type: ignore[arg-type]
                page_start=raw["page_start"],  # type: ignore[arg-type]
                page_end=raw["page_end"],  # type: ignore[arg-type]
                section_path=tuple(raw["section_path"]),  # type: ignore[arg-type]
                body_text=body,
                equations=eqs_tuple,
                definitions=defs_tuple,
                segment_ids=tuple(raw["segment_ids"]),  # type: ignore[arg-type]
            )
        )

    all_eqs: list[str] = []
    all_defs: list[str] = []
    for s in merged_sections:
        for e in s.equations:
            if e not in all_eqs:
                all_eqs.append(e)
        for d in s.definitions:
            if d not in all_defs:
                all_defs.append(d)

    hdoc = HierarchicalDocument(
        source_id=doc.source_id,
        filename=filename,
        content_hash=content_hash,
        total_pages=max_page,
        outline=tuple(s.title for s in merged_sections),
        sections=tuple(merged_sections),
        all_equations=tuple(all_eqs),
        all_definitions=tuple(all_defs),
    )
    if len(_DOC_CACHE) > 64:
        _DOC_CACHE.clear()
    _DOC_CACHE[cache_key] = hdoc
    return hdoc
