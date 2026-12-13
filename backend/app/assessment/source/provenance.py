"""Source provenance metadata for classified blocks and generated questions."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SourceProvenance:
    source_id: str
    filename: str
    section_id: str
    section_title: str
    page_number: int | None = None
    segment_id: str = ""
    section_path: tuple[str, ...] = ()

    def to_ref_string(self) -> str:
        parts = [self.filename]
        if self.section_title:
            parts.append(self.section_title)
        if self.page_number is not None:
            parts.append(f"p.{self.page_number}")
        return " — ".join(parts)

    def to_dict(self) -> dict[str, object]:
        return {
            "source_id": self.source_id,
            "filename": self.filename,
            "section_id": self.section_id,
            "section_title": self.section_title,
            "page_number": self.page_number,
            "segment_id": self.segment_id,
            "section_path": list(self.section_path),
        }
