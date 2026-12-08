"""BLOL parser: converts validated token streams into immutable AST nodes."""

from __future__ import annotations

import json
from typing import Any

from lark import Token, Transformer, Tree, v_args
from lark.exceptions import UnexpectedCharacters, UnexpectedInput, UnexpectedToken, VisitError

from .ast import (
    BindingStmtNode,
    BlockNode,
    IdentNode,
    ListNode,
    LiteralNode,
    OperationNode,
    OperationStmtNode,
    ProgramNode,
    RangeNode,
    RefNode,
    StatementNode,
    ValueNode,
)
from .errors import (
    BLOLSyntaxError,
    InvalidPropertyError,
    LexicalError,
    SourceSpan,
    VersionCompatibilityError,
)
from .lexer import MAX_NESTING_DEPTH, MAX_STATEMENTS, get_lark_parser, validate_source_bounds

SUPPORTED_BLOL_VERSION = "0.1"


def _span_from_meta(meta: Any) -> SourceSpan:
    line = getattr(meta, "line", 1) or 1
    col = getattr(meta, "column", 1) or 1
    end_line = getattr(meta, "end_line", line) or line
    end_col = getattr(meta, "end_column", col) or col
    return SourceSpan(line=line, column=col, end_line=end_line, end_column=end_col)


def _span_from_token(tok: Token) -> SourceSpan:
    line = tok.line or 1
    col = tok.column or 1
    end_line = tok.end_line or line
    end_col = tok.end_column or (col + len(tok.value))
    return SourceSpan(line=line, column=col, end_line=end_line, end_column=end_col)


def _unescape_string(raw: str, span: SourceSpan) -> str:
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LexicalError(
            f"Invalid string literal at line {span.line}, column {span.column}.",
            code="BLOL-L005",
            span=span,
        ) from exc
    if not isinstance(value, str):
        raise LexicalError("Invalid string literal.", code="BLOL-L005", span=span)
    return value


class _ASTTransformer(Transformer[Token, ProgramNode]):
    """Transforms a Lark parse tree into an immutable BLOL AST."""

    def start(self, items: list[Any]) -> ProgramNode:
        version_str, version_span = items[0]
        statements: tuple[StatementNode, ...] = tuple(items[1:])
        if len(statements) > MAX_STATEMENTS:
            raise BLOLSyntaxError(
                f"Program exceeds maximum of {MAX_STATEMENTS} statements.",
                code="BLOL-S003",
                span=statements[MAX_STATEMENTS].span,
            )
        end_span = statements[-1].span if statements else version_span
        prog_span = SourceSpan(
            line=version_span.line,
            column=version_span.column,
            end_line=end_span.end_line,
            end_column=end_span.end_column,
        )
        prog = ProgramNode(version=version_str, statements=statements, span=prog_span)
        _check_nesting_depth(prog)
        return prog

    @v_args(meta=True)
    def version_decl(self, meta: Any, items: list[Any]) -> tuple[str, SourceSpan]:
        tok: Token = items[0]
        span = _span_from_meta(meta)
        version = _unescape_string(tok.value, _span_from_token(tok))
        if version != SUPPORTED_BLOL_VERSION:
            raise VersionCompatibilityError(
                f"Unsupported BLOL version {version!r}. Expected {SUPPORTED_BLOL_VERSION!r}.",
                code="BLOL-V001",
                span=span,
                hint=f'Use `blol "{SUPPORTED_BLOL_VERSION}"` at the top of the script.',
            )
        return version, span

    @v_args(meta=True)
    def binding_stmt(self, meta: Any, items: list[Any]) -> BindingStmtNode:
        ident_tok: Token = items[0]
        op_node: OperationNode = items[1]
        return BindingStmtNode(
            name=ident_tok.value,
            operation=op_node,
            span=_span_from_meta(meta),
        )

    @v_args(meta=True)
    def operation_stmt(self, meta: Any, items: list[Any]) -> OperationStmtNode:
        op_node: OperationNode = items[0]
        return OperationStmtNode(operation=op_node, span=_span_from_meta(meta))

    @v_args(meta=True)
    def operation_expr(self, meta: Any, items: list[Any]) -> OperationNode:
        op_tok: Token = items[0]
        args: tuple[ValueNode, ...] = ()
        properties: tuple[tuple[str, ValueNode], ...] = ()
        for item in items[1:]:
            if isinstance(item, tuple) and item and item[0] == "__args__":
                args = item[1]
            elif isinstance(item, BlockNode):
                properties = item.properties
        return OperationNode(
            op_name=op_tok.value,
            args=args,
            properties=properties,
            span=_span_from_meta(meta),
        )

    def arg_list(self, items: list[ValueNode]) -> tuple[str, tuple[ValueNode, ...]]:
        return ("__args__", tuple(items))

    @v_args(meta=True)
    def block(self, meta: Any, items: list[tuple[str, ValueNode, SourceSpan]]) -> BlockNode:
        seen: set[str] = set()
        props: list[tuple[str, ValueNode]] = []
        for key, val, prop_span in items:
            if key in seen:
                raise InvalidPropertyError(
                    f"Duplicate property {key!r} in block.",
                    code="BLOL-M005",
                    span=prop_span,
                    field=key,
                )
            seen.add(key)
            props.append((key, val))
        return BlockNode(properties=tuple(props), span=_span_from_meta(meta))

    @v_args(meta=True)
    def property(self, meta: Any, items: list[Any]) -> tuple[str, ValueNode, SourceSpan]:
        key_tok: Token = items[0]
        val: ValueNode = items[1]
        return key_tok.value, val, _span_from_meta(meta)

    @v_args(meta=True)
    def ref_expr(self, meta: Any, items: list[Any]) -> RefNode:
        kind_tok: Token = items[0]
        target, is_symbolic = items[1]
        seen: set[str] = set()
        opts: list[tuple[str, ValueNode]] = []
        for key, val, prop_span in items[2:]:
            if key in seen:
                raise InvalidPropertyError(
                    f"Duplicate option {key!r} in reference constructor.",
                    code="BLOL-M005",
                    span=prop_span,
                    field=key,
                )
            seen.add(key)
            opts.append((key, val))
        return RefNode(
            kind=kind_tok.value,
            target=target,
            is_symbolic_target=is_symbolic,
            options=tuple(opts),
            span=_span_from_meta(meta),
        )

    def str_target(self, items: list[Token]) -> tuple[str, bool]:
        tok = items[0]
        return _unescape_string(tok.value, _span_from_token(tok)), False

    def sym_target(self, items: list[Token]) -> tuple[str, bool]:
        return items[0].value, True

    @v_args(meta=True)
    def list_lit(self, meta: Any, items: list[Any]) -> ListNode:
        elems = tuple(items[0]) if items else ()
        return ListNode(elements=elems, span=_span_from_meta(meta))

    def list_elems(self, items: list[Any]) -> list[ValueNode]:
        if len(items) == 1:
            return [items[0]]
        return [items[0], *items[1]]

    @v_args(meta=True)
    def range_lit(self, meta: Any, items: list[Token]) -> RangeNode:
        start = int(items[0].value)
        end = int(items[-1].value)
        return RangeNode(start=start, end=end, span=_span_from_meta(meta))

    @v_args(meta=True)
    def bool_true(self, meta: Any, items: list[Any]) -> LiteralNode:
        return LiteralNode(kind="bool", value=True, span=_span_from_meta(meta))

    @v_args(meta=True)
    def bool_false(self, meta: Any, items: list[Any]) -> LiteralNode:
        return LiteralNode(kind="bool", value=False, span=_span_from_meta(meta))

    @v_args(meta=True)
    def str_lit(self, meta: Any, items: list[Token]) -> LiteralNode:
        span = _span_from_meta(meta)
        return LiteralNode(
            kind="string",
            value=_unescape_string(items[0].value, span),
            span=span,
        )

    @v_args(meta=True)
    def int_lit(self, meta: Any, items: list[Token]) -> LiteralNode:
        return LiteralNode(kind="int", value=int(items[0].value), span=_span_from_meta(meta))

    @v_args(meta=True)
    def float_lit(self, meta: Any, items: list[Token]) -> LiteralNode:
        return LiteralNode(kind="float", value=float(items[0].value), span=_span_from_meta(meta))

    @v_args(meta=True)
    def ident_val(self, meta: Any, items: list[Token]) -> IdentNode:
        return IdentNode(name=items[0].value, span=_span_from_meta(meta))


def _check_nesting_depth(program: ProgramNode) -> None:
    def _walk(node: Any, depth: int) -> None:
        if depth > MAX_NESTING_DEPTH:
            span = getattr(node, "span", program.span)
            raise BLOLSyntaxError(
                f"AST nesting depth exceeds maximum of {MAX_NESTING_DEPTH}.",
                code="BLOL-S004",
                span=span,
            )
        if isinstance(node, ListNode):
            for el in node.elements:
                _walk(el, depth + 1)
        elif isinstance(node, BlockNode):
            for _, val in node.properties:
                _walk(val, depth + 1)
        elif isinstance(node, RefNode):
            for _, val in node.options:
                _walk(val, depth + 1)

    for stmt in program.statements:
        op = stmt.operation
        for arg in op.args:
            _walk(arg, 1)
        for _, val in op.properties:
            _walk(val, 1)


def parse(source: str) -> ProgramNode:
    """Parse BLOL source code into an immutable ProgramNode AST.

    Never executes operations, touches storage, or calls external services.
    """
    validate_source_bounds(source)
    if not source.strip():
        raise BLOLSyntaxError(
            "Empty BLOL source. Expected `blol \"0.1\"` version declaration.",
            code="BLOL-S002",
            span=SourceSpan(1, 1, 1, 1),
            hint='Start the script with `blol "0.1"`.',
        )

    parser = get_lark_parser()
    try:
        tree: Tree[Token] = parser.parse(source)
        return _ASTTransformer().transform(tree)
    except VisitError as exc:
        if isinstance(exc.orig_exc, (LexicalError, BLOLSyntaxError, VersionCompatibilityError, InvalidPropertyError)):
            raise exc.orig_exc from exc
        raise BLOLSyntaxError(str(exc.orig_exc), code="BLOL-S001") from exc
    except UnexpectedCharacters as exc:
        span = SourceSpan(exc.line, exc.column, exc.line, exc.column + 1)
        raise LexicalError(
            f"Unexpected character {exc.char!r} at line {exc.line}, column {exc.column}.",
            code="BLOL-L001",
            span=span,
        ) from exc
    except (UnexpectedToken, UnexpectedInput) as exc:
        line = getattr(exc, "line", 1) or 1
        col = getattr(exc, "column", 1) or 1
        span = SourceSpan(line, col, line, col + 1)
        token_val = getattr(exc, "token", None)
        tok_desc = f" near {token_val.value!r}" if token_val is not None else ""
        raise BLOLSyntaxError(
            f"Syntax error{tok_desc} at line {line}, column {col}.",
            code="BLOL-S001",
            span=span,
            hint='Ensure the script starts with `blol "0.1"` and all blocks/lists are properly closed.',
        ) from exc
