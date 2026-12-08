"""Deterministic content segmentation with stable IDs and provenance."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from .extractors import ExtractedBlock


@dataclass(frozen=True)
class Segment:
    segment_id: str
    order_index: int
    kind: str
    text: str
    page_number: int | None
    section_path: tuple[str, ...]
    source_id: str
    filename: str


def _make_segment_id(source_id: str, order_index: int, text: str) -> str:
    digest = hashlib.sha256(f"{source_id}:{order_index}:{text}".encode("utf-8")).hexdigest()[:12]
    return f"seg_{order_index}_{digest}"


def segment_blocks(
    blocks: tuple[ExtractedBlock, ...],
    *,
    source_id: str,
    filename: str,
    max_chars: int = 1500,
) -> tuple[Segment, ...]:
    """Convert extracted blocks into ordered, size-bounded segments with provenance."""
    segments: list[Segment] = []
    idx = 0

    for block in blocks:
        text = block.text.strip()
        if not text:
            continue
        if len(text) <= max_chars or block.kind in {"heading", "table"}:
            segments.append(
                Segment(
                    segment_id=_make_segment_id(source_id, idx, text),
                    order_index=idx,
                    kind=block.kind,
                    text=text,
                    page_number=block.page_number,
                    section_path=block.section_path,
                    source_id=source_id,
                    filename=filename,
                )
            )
            idx += 1
        else:
            start = 0
            while start < len(text):
                chunk = text[start : start + max_chars].strip()
                if chunk:
                    segments.append(
                        Segment(
                            segment_id=_make_segment_id(source_id, idx, chunk),
                            order_index=idx,
                            kind=block.kind,
                            text=chunk,
                            page_number=block.page_number,
                            section_path=block.section_path,
                            source_id=source_id,
                            filename=filename,
                        )
                    )
                    idx += 1
                start += max_chars

    return tuple(segments)
