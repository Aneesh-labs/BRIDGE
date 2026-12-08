"""Structured error hierarchy for BLOL."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SourceSpan:
    """1-based inclusive source location."""

    line: int
    column: int
    end_line: int
    end_column: int

    def to_dict(self) -> dict[str, int]:
        return {
            "line": self.line,
            "column": self.column,
            "end_line": self.end_line,
            "end_column": self.end_column,
        }


class BLOLError(Exception):
    """Base structured error for all BLOL compiler and runtime failures."""

    default_code = "BLOL-X000"
    category = "BLOLError"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        span: SourceSpan | None = None,
        operation: str | None = None,
        field: str | None = None,
        hint: str | None = None,
        safe_details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code or self.default_code
        self.message = message
        self.span = span
        self.operation = operation
        self.field = field
        self.hint = hint
        self.safe_details = dict(safe_details) if safe_details else {}

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "code": self.code,
            "category": self.category,
            "message": self.message,
        }
        if self.span is not None:
            payload["span"] = self.span.to_dict()
        if self.operation is not None:
            payload["operation"] = self.operation
        if self.field is not None:
            payload["field"] = self.field
        if self.hint is not None:
            payload["hint"] = self.hint
        if self.safe_details:
            payload["details"] = self.safe_details
        return payload


class LexicalError(BLOLError):
    default_code = "BLOL-L001"
    category = "LexicalError"


class BLOLSyntaxError(BLOLError):
    default_code = "BLOL-S001"
    category = "SyntaxError"


class VersionCompatibilityError(BLOLError):
    default_code = "BLOL-V001"
    category = "VersionCompatibilityError"


class SemanticError(BLOLError):
    default_code = "BLOL-M001"
    category = "SemanticError"


class UnknownIdentifierError(SemanticError):
    default_code = "BLOL-M002"
    category = "UnknownIdentifierError"


class UnknownOperationError(SemanticError):
    default_code = "BLOL-O001"
    category = "UnknownOperationError"


class TypeMismatchError(BLOLError):
    default_code = "BLOL-T001"
    category = "TypeMismatchError"


class MissingArgumentError(SemanticError):
    default_code = "BLOL-M003"
    category = "MissingArgumentError"


class InvalidPropertyError(SemanticError):
    default_code = "BLOL-M004"
    category = "InvalidPropertyError"


class PermissionDeniedError(BLOLError):
    default_code = "BLOL-P001"
    category = "PermissionDeniedError"


class CapabilityUnavailableError(BLOLError):
    default_code = "BLOL-C001"
    category = "CapabilityUnavailableError"


class UnsupportedOperationError(BLOLError):
    default_code = "BLOL-O002"
    category = "UnsupportedOperationError"


class ExecutionError(BLOLError):
    default_code = "BLOL-X001"
    category = "ExecutionError"


class ProviderError(ExecutionError):
    default_code = "BLOL-A001"
    category = "ProviderError"


class OutputValidationError(ExecutionError):
    default_code = "BLOL-V002"
    category = "OutputValidationError"


class StorageError(ExecutionError):
    default_code = "BLOL-X002"
    category = "StorageError"
