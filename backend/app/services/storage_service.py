"""Storage abstraction separating database metadata from future original-file storage."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class FileStorageReference:
    """Provider-agnostic pointer to an original uploaded file."""

    storage_key: str
    provider: str
    checksum: str
    size_bytes: int


class ObjectStorageInterface(ABC):
    """Abstract interface for Layer 1 original-file storage (implemented in Cycle 3)."""

    @abstractmethod
    async def put_object(
        self, *, key: str, data: bytes, content_type: str
    ) -> FileStorageReference: ...

    @abstractmethod
    async def get_object(self, *, key: str) -> bytes: ...

    @abstractmethod
    async def delete_object(self, *, key: str) -> None: ...

    @abstractmethod
    async def exists(self, *, key: str) -> bool: ...
