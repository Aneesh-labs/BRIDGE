"""BLOL lexical analyzer and Lark grammar definition."""

from __future__ import annotations

from dataclasses import dataclass

from lark import Lark, Token
from lark.exceptions import UnexpectedCharacters, UnexpectedInput, UnexpectedToken

from .errors import LexicalError, SourceSpan

MAX_SOURCE_BYTES = 65_536
MAX_STATEMENTS = 50
MAX_NESTING_DEPTH = 16

BLOL_GRAMMAR = r"""
start: version_decl statement*

version_decl: "blol" STRING_LIT ";"?

?statement: binding_stmt
          | operation_stmt

binding_stmt: "let" LOWER_IDENT "=" operation_expr ";"?
operation_stmt: operation_expr ";"?

operation_expr: UPPER_IDENT arg_list? block?

arg_list: primary_arg ("," primary_arg)*

?primary_arg: STRING_LIT       -> str_lit
            | ref_expr
            | list_lit
            | LOWER_IDENT      -> ident_val

block: "{" property* "}"
property: LOWER_IDENT ":" value ","?

?value: ref_expr
      | range_lit
      | FLOAT_LIT              -> float_lit
      | INT_LIT                -> int_lit
      | bool_lit
      | STRING_LIT             -> str_lit
      | list_lit
      | block
      | LOWER_IDENT            -> ident_val

ref_expr: LOWER_IDENT "(" ref_target ("," property)* ")"
?ref_target: STRING_LIT        -> str_target
           | LOWER_IDENT       -> sym_target

list_lit: "[" "]"
        | "[" list_elems "]"

list_elems: value
          | value ","
          | value "," list_elems

range_lit: INT_LIT DOTDOT INT_LIT

DOTDOT: ".."

bool_lit: "true"               -> bool_true
        | "false"              -> bool_false

UPPER_IDENT: /[A-Z][A-Z0-9_]*/
LOWER_IDENT: /[a-z][a-z0-9_]*/
FLOAT_LIT: /-?[0-9]+\.[0-9]+/
INT_LIT: /-?[0-9]+/
STRING_LIT: /"(?:[^"\\\n\r]|\\["\\nrt]|\\u[0-9a-fA-F]{4})*"/

WS: /[ \t\r\n]+/
LINE_COMMENT: /\/\/[^\n]*/
BLOCK_COMMENT: /\/\*[\s\S]*?\*\//

%ignore WS
%ignore LINE_COMMENT
%ignore BLOCK_COMMENT
"""


@dataclass(frozen=True)
class BLOLToken:
    """A single lexical token with source span."""

    type: str
    value: str
    span: SourceSpan


_LEXER_PARSER = Lark(
    BLOL_GRAMMAR,
    parser="lalr",
    propagate_positions=True,
    maybe_placeholders=False,
)


def get_lark_parser() -> Lark:
    """Return the shared, stateless BLOL Lark parser instance."""
    return _LEXER_PARSER


def validate_source_bounds(source: str) -> None:
    """Validate basic source size and type constraints before lexing."""
    if not isinstance(source, str):
        raise LexicalError("BLOL source must be a string.", code="BLOL-L002")
    if len(source.encode("utf-8")) > MAX_SOURCE_BYTES:
        raise LexicalError(
            f"BLOL source exceeds maximum allowed size of {MAX_SOURCE_BYTES} bytes.",
            code="BLOL-L003",
            hint="Split large workflows into smaller BLOL units.",
        )


def _token_span(tok: Token) -> SourceSpan:
    line = tok.line or 1
    col = tok.column or 1
    end_line = tok.end_line or line
    end_col = tok.end_column or (col + len(tok.value))
    return SourceSpan(line=line, column=col, end_line=end_line, end_column=end_col)


def tokenize(source: str) -> list[BLOLToken]:
    """Tokenize BLOL source into a list of BLOLToken objects without executing anything."""
    validate_source_bounds(source)
    tokens: list[BLOLToken] = []
    try:
        for tok in _LEXER_PARSER.lex(source):
            tokens.append(
                BLOLToken(
                    type=tok.type,
                    value=tok.value,
                    span=_token_span(tok),
                )
            )
    except UnexpectedCharacters as exc:
        span = SourceSpan(
            line=exc.line,
            column=exc.column,
            end_line=exc.line,
            end_column=exc.column + 1,
        )
        hint = None
        if exc.char == '"':
            hint = "Check for an unterminated string literal or invalid escape sequence."
        raise LexicalError(
            f"Unexpected character {exc.char!r} at line {exc.line}, column {exc.column}.",
            code="BLOL-L001",
            span=span,
            hint=hint,
        ) from exc
    except (UnexpectedToken, UnexpectedInput) as exc:
        span = SourceSpan(
            line=getattr(exc, "line", 1) or 1,
            column=getattr(exc, "column", 1) or 1,
            end_line=getattr(exc, "line", 1) or 1,
            end_column=(getattr(exc, "column", 1) or 1) + 1,
        )
        raise LexicalError(
            f"Lexical error at line {span.line}, column {span.column}.",
            code="BLOL-L004",
            span=span,
        ) from exc
    return tokens
