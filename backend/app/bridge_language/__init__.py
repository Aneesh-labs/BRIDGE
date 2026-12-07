"""BLOL — BRIDGE Learning Operations Language (Stage 2)."""

from .ast import ProgramNode, TypedProgram
from .errors import (
    BLOLError,
    BLOLSyntaxError,
    CapabilityUnavailableError,
    ExecutionError,
    InvalidPropertyError,
    LexicalError,
    MissingArgumentError,
    OutputValidationError,
    PermissionDeniedError,
    ProviderError,
    SemanticError,
    SourceSpan,
    StorageError,
    TypeMismatchError,
    UnknownIdentifierError,
    UnknownOperationError,
    UnsupportedOperationError,
    VersionCompatibilityError,
)
from .executor import ExecutionEngine, ExecutionResult
from .handlers import OutputValidator, register_vertical_slice_handlers
from .lexer import BLOLToken, tokenize
from .parser import SUPPORTED_BLOL_VERSION, parse
from .planner import ExecutionContext, ExecutionPlan, ExecutionPlanner, PermissionChecker
from .providers import AIProvider, DeterministicFakeProvider
from .registry import INTERNAL_CAPABILITIES, OperationRegistry, create_default_registry
from .storage import InMemoryTestStorage, StorageBackend, StoredMaterial
from .validator import SemanticValidator


def compile_blol(
    source: str,
    *,
    registry: OperationRegistry | None = None,
) -> ExecutionPlan:
    """Compile BLOL source through Lexer -> Parser -> Validator -> Planner."""
    reg = registry or create_default_registry()
    ast = parse(source)
    typed_program = SemanticValidator(reg).validate(ast)
    return ExecutionPlanner(reg).plan(typed_program, source=source)


__all__ = [
    "AIProvider",
    "BLOLError",
    "BLOLSyntaxError",
    "BLOLToken",
    "CapabilityUnavailableError",
    "DeterministicFakeProvider",
    "ExecutionContext",
    "ExecutionEngine",
    "ExecutionError",
    "ExecutionPlan",
    "ExecutionPlanner",
    "ExecutionResult",
    "INTERNAL_CAPABILITIES",
    "InMemoryTestStorage",
    "InvalidPropertyError",
    "LexicalError",
    "MissingArgumentError",
    "OperationRegistry",
    "OutputValidationError",
    "OutputValidator",
    "PermissionChecker",
    "PermissionDeniedError",
    "ProgramNode",
    "ProviderError",
    "SUPPORTED_BLOL_VERSION",
    "SemanticError",
    "SemanticValidator",
    "SourceSpan",
    "StorageBackend",
    "StorageError",
    "StoredMaterial",
    "TypeMismatchError",
    "TypedProgram",
    "UnknownIdentifierError",
    "UnknownOperationError",
    "UnsupportedOperationError",
    "VersionCompatibilityError",
    "compile_blol",
    "create_default_registry",
    "parse",
    "register_vertical_slice_handlers",
    "tokenize",
]
