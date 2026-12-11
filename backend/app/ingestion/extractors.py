"""Format-specific document extraction adapters (PDF, DOCX, TXT/MD, PNG/JPEG)."""

from __future__ import annotations

import io
import shutil
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

import docx
import fitz  # PyMuPDF
from PIL import Image

from ..core.exceptions import AppException


@dataclass(frozen=True)
class ExtractedBlock:
    kind: Literal["heading", "paragraph", "table", "image_ocr"]
    text: str
    order_index: int
    page_number: int | None = None
    section_path: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ExtractionResult:
    blocks: tuple[ExtractedBlock, ...]
    extractor_name: str
    warnings: tuple[str, ...] = ()
    ocr_available: bool = True


class DocumentExtractor(ABC):
    """Common interface for replaceable format-specific extractors."""

    @abstractmethod
    def extract(self, data: bytes, *, filename: str) -> ExtractionResult: ...


class PDFExtractor(DocumentExtractor):
    """Extracts text and page boundaries from PDFs using PyMuPDF."""

    def extract(self, data: bytes, *, filename: str) -> ExtractionResult:
        try:
            doc = fitz.open(stream=data, filetype="pdf")
        except Exception as exc:
            raise AppException(
                f"Failed to open PDF {filename!r}.",
                error_code="EXTRACTION_FAILED",
                status_code=422,
            ) from exc

        blocks: list[ExtractedBlock] = []
        warnings: list[str] = []
        order = 0
        try:
            for page_idx in range(len(doc)):
                page = doc[page_idx]
                text = page.get_text("text").strip()
                if not text:
                    warnings.append(f"Page {page_idx + 1} has no extractable text (possible image-only page).")
                    continue
                for para in [p.strip() for p in text.split("\n\n") if p.strip()]:
                    blocks.append(
                        ExtractedBlock(
                            kind="paragraph",
                            text=para,
                            order_index=order,
                            page_number=page_idx + 1,
                        )
                    )
                    order += 1
        finally:
            doc.close()

        return ExtractionResult(
            blocks=tuple(blocks),
            extractor_name="pymupdf",
            warnings=tuple(warnings),
        )


class DOCXExtractor(DocumentExtractor):
    """Extracts headings, paragraphs, and tables from DOCX preserving order."""

    def extract(self, data: bytes, *, filename: str) -> ExtractionResult:
        try:
            document = docx.Document(io.BytesIO(data))
        except Exception as exc:
            raise AppException(
                f"Failed to open DOCX {filename!r}.",
                error_code="EXTRACTION_FAILED",
                status_code=422,
            ) from exc

        blocks: list[ExtractedBlock] = []
        section_stack: list[str] = []
        order = 0

        for para in document.paragraphs:
            text = para.text.strip()
            if not text:
                continue
            style_name = para.style.name if para.style else ""
            if style_name.startswith("Heading"):
                level = 1
                parts = style_name.split()
                if len(parts) > 1 and parts[1].isdigit():
                    level = int(parts[1])
                section_stack = section_stack[: level - 1] + [text]
                blocks.append(
                    ExtractedBlock(
                        kind="heading",
                        text=text,
                        order_index=order,
                        section_path=tuple(section_stack),
                        metadata={"level": level},
                    )
                )
            else:
                blocks.append(
                    ExtractedBlock(
                        kind="paragraph",
                        text=text,
                        order_index=order,
                        section_path=tuple(section_stack),
                    )
                )
            order += 1

        for table in document.tables:
            rows = [" | ".join(cell.text.strip() for cell in row.cells) for row in table.rows]
            table_text = "\n".join(r for r in rows if r.strip())
            if table_text:
                blocks.append(
                    ExtractedBlock(
                        kind="table",
                        text=table_text,
                        order_index=order,
                        section_path=tuple(section_stack),
                    )
                )
                order += 1

        return ExtractionResult(blocks=tuple(blocks), extractor_name="python-docx")


class TextMarkdownExtractor(DocumentExtractor):
    """Extracts headings and paragraph blocks from TXT and Markdown files."""

    def extract(self, data: bytes, *, filename: str) -> ExtractionResult:
        text = data.decode("utf-8")
        blocks: list[ExtractedBlock] = []
        section_stack: list[str] = []
        order = 0

        for raw_block in text.replace("\r\n", "\n").split("\n\n"):
            block = raw_block.strip()
            if not block:
                continue
            first_line = block.splitlines()[0].strip()
            if first_line.startswith("#"):
                hashes = len(first_line) - len(first_line.lstrip("#"))
                heading_text = first_line[hashes:].strip()
                if heading_text:
                    section_stack = section_stack[: hashes - 1] + [heading_text]
                    blocks.append(
                        ExtractedBlock(
                            kind="heading",
                            text=heading_text,
                            order_index=order,
                            section_path=tuple(section_stack),
                            metadata={"level": hashes},
                        )
                    )
                    order += 1
                    rest = "\n".join(block.splitlines()[1:]).strip()
                    if rest:
                        blocks.append(
                            ExtractedBlock(
                                kind="paragraph",
                                text=rest,
                                order_index=order,
                                section_path=tuple(section_stack),
                            )
                        )
                        order += 1
                    continue

            blocks.append(
                ExtractedBlock(
                    kind="paragraph",
                    text=block,
                    order_index=order,
                    section_path=tuple(section_stack),
                )
            )
            order += 1

        return ExtractionResult(blocks=tuple(blocks), extractor_name="text_markdown")


class OCRAdapter(ABC):
    """Abstract local OCR adapter."""

    @abstractmethod
    def is_available(self) -> bool: ...

    @abstractmethod
    def extract_text(self, image: Image.Image) -> str: ...


class TesseractOCRAdapter(OCRAdapter):
    """Checks for local Tesseract binary; never fabricates OCR output if unavailable."""

    def is_available(self) -> bool:
        if shutil.which("tesseract") is None:
            return False
        try:
            import pytesseract  # noqa: F401
            return True
        except ImportError:
            return False

    def extract_text(self, image: Image.Image) -> str:
        if not self.is_available():
            raise RuntimeError("Local Tesseract OCR engine is not available.")
        import pytesseract

        return pytesseract.image_to_string(image).strip()


class ImageExtractor(DocumentExtractor):
    """Validates image files with Pillow and delegates text extraction to OCRAdapter."""

    def __init__(self, ocr_adapter: OCRAdapter | None = None) -> None:
        self._ocr = ocr_adapter or TesseractOCRAdapter()

    def extract(self, data: bytes, *, filename: str) -> ExtractionResult:
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.verify()
            with Image.open(io.BytesIO(data)) as img:
                width, height = img.size
                fmt = img.format or "UNKNOWN"
                if not self._ocr.is_available():
                    return ExtractionResult(
                        blocks=(),
                        extractor_name="pillow+ocr_unavailable",
                        warnings=(
                            f"Image {filename!r} ({fmt} {width}x{height}) validated; local OCR engine unavailable.",
                        ),
                        ocr_available=False,
                    )
                text = self._ocr.extract_text(img)
                blocks = (
                    (
                        ExtractedBlock(
                            kind="image_ocr",
                            text=text,
                            order_index=0,
                            metadata={"width": width, "height": height, "format": fmt},
                        ),
                    )
                    if text
                    else ()
                )
                return ExtractionResult(
                    blocks=blocks,
                    extractor_name="pillow+tesseract",
                    ocr_available=True,
                )
        except AppException:
            raise
        except Exception as exc:
            raise AppException(
                f"Corrupt or unreadable image {filename!r}.",
                error_code="EXTRACTION_FAILED",
                status_code=422,
            ) from exc


def get_extractor_for_extension(
    ext: str, *, ocr_adapter: OCRAdapter | None = None
) -> DocumentExtractor:
    mapping: dict[str, DocumentExtractor] = {
        ".pdf": PDFExtractor(),
        ".docx": DOCXExtractor(),
        ".txt": TextMarkdownExtractor(),
        ".md": TextMarkdownExtractor(),
        ".png": ImageExtractor(ocr_adapter),
        ".jpg": ImageExtractor(ocr_adapter),
        ".jpeg": ImageExtractor(ocr_adapter),
    }
    extractor = mapping.get(ext.lower())
    if extractor is None:
        raise AppException(
            f"No extractor registered for extension {ext!r}.",
            error_code="UNSUPPORTED_MEDIA_TYPE",
            status_code=415,
        )
    return extractor
