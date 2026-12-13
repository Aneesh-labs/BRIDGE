"""Object storage domain exceptions."""

from __future__ import annotations

from ..core.exceptions import AppException


class StorageError(AppException):
    """Raised when an object storage operation fails."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "STORAGE_ERROR",
        status_code: int = 500,
    ) -> None:
        super().__init__(message, error_code=error_code, status_code=status_code)
