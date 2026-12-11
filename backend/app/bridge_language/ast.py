"""Immutable Abstract Syntax Tree (AST) and Typed AST nodes for BLOL."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Union

from .errors import SourceSpan
from .types import BLOLType


@dataclass(frozen=True)
class LiteralNode:
    kind: str  # "string", "int", "float", "bool"
    value: Any
    span: SourceSpan


@dataclass(frozen=True)
class RangeNode:
    start: int
    end: int
    span: SourceSpan


@dataclass(frozen=True)
class IdentNode:
    """Bare lowercase identifier: either a local `let` binding ref or an enum symbol."""

    name: str
    span: SourceSpan


@dataclass(frozen=True)
class RefNode:
    kind: str  # "material", "concept", "learner", "session", "assessment", "artifact"
    target: str
    is_symbolic_target: bool
    options: tuple[tuple[str, ValueNode], ...]
    span: SourceSpan


@dataclass(frozen=True)
class ListNode:
    elements: tuple[ValueNode, ...]
    span: SourceSpan


@dataclass(frozen=True)
class BlockNode:
    properties: tuple[tuple[str, ValueNode], ...]
    span: SourceSpan

    def as_dict(self) -> dict[str, ValueNode]:
        return dict(self.properties)


ValueNode = Union[
    LiteralNode,
    RangeNode,
    IdentNode,
    RefNode,
    ListNode,
    BlockNode,
]


@dataclass(frozen=True)
class OperationNode:
    op_name: str
    args: tuple[ValueNode, ...]
    properties: tuple[tuple[str, ValueNode], ...]
    span: SourceSpan

    def properties_dict(self) -> dict[str, ValueNode]:
        return dict(self.properties)


@dataclass(frozen=True)
class BindingStmtNode:
    name: str
    operation: OperationNode
    span: SourceSpan


@dataclass(frozen=True)
class OperationStmtNode:
    operation: OperationNode
    span: SourceSpan


StatementNode = Union[BindingStmtNode, OperationStmtNode]


@dataclass(frozen=True)
class ProgramNode:
    version: str
    statements: tuple[StatementNode, ...]
    span: SourceSpan


# --- Typed AST ---


@dataclass(frozen=True)
class TypedValue:
    node: ValueNode
    blol_type: BLOLType
    resolved_value: Any
    referenced_binding: str | None = None


@dataclass(frozen=True)
class TypedOperation:
    op_name: str
    op_version: str
    args: tuple[TypedValue, ...]
    properties: Mapping[str, TypedValue]
    output_type: BLOLType
    span: SourceSpan


@dataclass(frozen=True)
class TypedStatement:
    binding_name: str | None
    operation: TypedOperation
    span: SourceSpan


@dataclass(frozen=True)
class TypedProgram:
    version: str
    statements: tuple[TypedStatement, ...]
    bindings: Mapping[str, BLOLType]
    span: SourceSpan
