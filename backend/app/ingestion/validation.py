"""File validation, magic-byte signature checking, and safe storage key generation."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from pathlib import Path

from ..core.exceptions import AppException

DEFAULT_MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MiB

ALLOWED_FORMATS: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/octet-stream",
    },
    ".txt": {"text/plain"},
    ".md": {"text/markdown", "text/plain"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".webp": {"image/webp"},
}


@dataclass(frozen=True)
class ValidatedUpload:
    original_filename: str
    extension: str
    media_type: str
    file_size: int
    checksum: str
    storage_key: str


def _check_signature(ext: str, data: bytes) -> None:
    if len(data) == 0:
        raise AppException("Uploaded file is empty.", error_code="EMPTY_FILE", status_code=400)
    if ext == ".pdf" and not data.startswith(b"%PDF-"):
        raise AppException("Invalid PDF file signature.", error_code="INVALID_FILE_SIGNATURE", status_code=400)
    if ext == ".docx" and not data.startswith(b"PK\x03\x04"):
        raise AppException("Invalid DOCX file signature.", error_code="INVALID_FILE_SIGNATURE", status_code=400)
    if ext == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise AppException("Invalid PNG file signature.", error_code="INVALID_FILE_SIGNATURE", status_code=400)
    if ext in {".jpg", ".jpeg"} and not data.startswith(b"\xff\xd8\xff"):
        raise AppException("Invalid JPEG file signature.", error_code="INVALID_FILE_SIGNATURE", status_code=400)
    if ext == ".webp" and not (len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"):
        raise AppException("Invalid WEBP file signature.", error_code="INVALID_FILE_SIGNATURE", status_code=400)
    if ext in {".txt", ".md"}:
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise AppException(
                "Text/Markdown file must be valid UTF-8.",
                error_code="INVALID_FILE_ENCODING",
                status_code=400,
            ) from exc


def validate_upload(
    *,
    filename: str,
    content_type: str,
    data: bytes,
    user_id: uuid.UUID,
    max_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
) -> ValidatedUpload:
    """Validate filename, extension, MIME type, size, and magic-byte signature."""
    clean_name = Path(filename).name
    if not clean_name or clean_name in {".", ".."}:
        raise AppException("Invalid filename.", error_code="INVALID_FILENAME", status_code=400)

    ext = Path(clean_name).suffix.lower()
    if ext not in ALLOWED_FORMATS:
        raise AppException(
            f"Unsupported file extension {ext!r}.",
            error_code="UNSUPPORTED_MEDIA_TYPE",
            status_code=415,
        )

    normalized_mime = content_type.split(";")[0].strip().lower()
    if normalized_mime not in ALLOWED_FORMATS[ext]:
        raise AppException(
            f"MIME type {normalized_mime!r} does not match extension {ext!r}.",
            error_code="INVALID_MIME_TYPE",
            status_code=415,
        )

    if len(data) > max_bytes:
        raise AppException(
            f"File size {len(data)} bytes exceeds maximum limit of {max_bytes} bytes.",
            error_code="FILE_TOO_LARGE",
            status_code=413,
        )

    _check_signature(ext, data)
    checksum = hashlib.sha256(data).hexdigest()
    storage_key = f"users/{user_id}/sources/{uuid.uuid4().hex}{ext}"

    return ValidatedUpload(
        original_filename=clean_name,
        extension=ext,
        media_type=normalized_mime,
        file_size=len(data),
        checksum=checksum,
        storage_key=storage_key,
    )


async def read_upload_with_limit(
    upload: object,
    *,
    max_bytes: int,
    chunk_size: int = 65536,
) -> tuple[bytes, str]:
    """Read an UploadFile incrementally, enforcing max_bytes and computing SHA-256."""
    buf = bytearray()
    hasher = hashlib.sha256()
    while True:
        chunk: bytes = await upload.read(chunk_size)  # type: ignore[attr-defined]
        if not chunk:
            break
        if len(buf) + len(chunk) > max_bytes:
            raise AppException(
                f"Uploaded file exceeds maximum allowed size of {max_bytes} bytes.",
                error_code="FILE_TOO_LARGE",
                status_code=413,
            )
        buf.extend(chunk)
        hasher.update(chunk)
    return bytes(buf), hasher.hexdigest()
