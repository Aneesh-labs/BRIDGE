"""Tests for BLOL lexer, parser, AST immutability, and canonical golden examples."""

from __future__ import annotations

import dataclasses
import random

import pytest

from app.bridge_language import (
    BLOLSyntaxError,
    InvalidPropertyError,
    LexicalError,
    VersionCompatibilityError,
    parse,
    tokenize,
)
from app.bridge_language.ast import BindingStmtNode, OperationStmtNode
from app.bridge_language.lexer import MAX_SOURCE_BYTES


def test_tokenize_all_token_kinds_and_comments() -> None:
    src = (
        'blol "0.1" // line comment\n'
        "/* block\ncomment */\n"
        'let x = EXPLAIN "Gravity" { depth: advanced, formal: true, weight: 1.5, pages: 1..4 }\n'
    )
    tokens = tokenize(src)
    types = [t.type for t in tokens]
    assert "STRING_LIT" in types
    assert "UPPER_IDENT" in types
    assert "LOWER_IDENT" in types
    assert "FLOAT_LIT" in types
    assert "INT_LIT" in types
    assert "DOTDOT" in types
    assert tokens[0].span.line == 1
    assert tokens[0].span.column == 1


@pytest.mark.parametrize(
    "bad_src",
    [
        'blol "0.1"\nEXPLAIN "Topic" { bad: @invalid }',
        'blol "0.1"\nEXPLAIN "unterminated',
    ],
)
def test_lexer_rejects_invalid_characters_and_unterminated_strings(bad_src: str) -> None:
    with pytest.raises(LexicalError) as exc_info:
        tokenize(bad_src)
    assert exc_info.value.span is not None
    assert exc_info.value.code.startswith("BLOL-L")


def test_lexer_rejects_oversized_input() -> None:
    oversized = 'blol "0.1"\n' + ("a" * (MAX_SOURCE_BYTES + 10))
    with pytest.raises(LexicalError, match="maximum allowed size"):
        tokenize(oversized)


def test_parser_canonical_twelve_examples_parse_cleanly() -> None:
    examples = [
        'blol "0.1"\nEXPLAIN "Newton\'s Second Law" { for: learner(current), style: conceptual, depth: intermediate }',
        'blol "0.1"\nEXPLAIN "Entropy" { using: [material("Physics.pdf", pages: 12..15)], include: [derivation, examples] }',
        'blol "0.1"\nQUIZ concept("bio:respiration") { count: 8, types: [mcq, short_answer, numerical], difficulty: adaptive }',
        'blol "0.1"\nDERIVE concept("calc:euler_lagrange") { from: [concept("calc:var")], verify_steps: true }',
        'blol "0.1"\nCOMPARE [concept("bio:mitosis"), concept("bio:meiosis")] { dimensions: ["stages"] }',
        'blol "0.1"\nlet n = EXPLAIN concept("c:1") {}\nQUIZ n { count: 3 }',
        'blol "0.1"\nDEFINE concept("la:eigenvalue") { formal: true }',
        'blol "0.1"\nSOLVE "x^2 = 4" { method: algebraic, show_steps: true, verify: true }',
        'blol "0.1"\nSUMMARISE material("Chem.pdf", pages: 1..10) { format: structured_outline, max_length: 500 }',
        'blol "0.1"\nASSESS [concept("c:1")] { count: 10, time_limit_mins: 30 }',
        'blol "0.1"\nPLAN "Finals" { exam_date: "2027-01-15", hours_per_day: 2.5 }',
        'blol "0.1"\nVISUALISE "sin(x)/x" { kind: graph, domain: -10..10 }',
    ]
    for src in examples:
        prog = parse(src)
        assert prog.version == "0.1"
        assert len(prog.statements) >= 1


def test_ast_nodes_are_immutable() -> None:
    prog = parse('blol "0.1"\nlet exp = EXPLAIN "Heat" { depth: introductory }')
    assert isinstance(prog.statements[0], BindingStmtNode)
    with pytest.raises(dataclasses.FrozenInstanceError):
        prog.version = "0.2"  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        prog.statements[0].name = "other"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("bad_src", "expected_exc"),
    [
        ("", BLOLSyntaxError),
        ('EXPLAIN "No header"', BLOLSyntaxError),
        ('blol "9.9"\nEXPLAIN "Bad version"', VersionCompatibilityError),
        ('blol "0.1"\nEXPLAIN "Unclosed" { depth: advanced', BLOLSyntaxError),
        ('blol "0.1"\nEXPLAIN "Dup" { depth: advanced, depth: introductory }', InvalidPropertyError),
        ('blol "0.1"\nEXPLAIN "Bad list" { include: [derivation,,] }', BLOLSyntaxError),
        ('blol "0.1"\nEXPLAIN "Bad range" { pages: 1.. }', BLOLSyntaxError),
    ],
)
def test_parser_rejects_malformed_programs(bad_src: str, expected_exc: type[Exception]) -> None:
    with pytest.raises(expected_exc):
        parse(bad_src)


def test_parser_enforces_statement_and_nesting_limits() -> None:
    many_stmts = 'blol "0.1"\n' + "\n".join('EXPLAIN "T"' for _ in range(55))
    with pytest.raises(BLOLSyntaxError, match="maximum of 50 statements"):
        parse(many_stmts)

    deep = 'blol "0.1"\nEXPLAIN "T" { a: ' + ("[" * 18) + "1" + ("]" * 18) + " }"
    with pytest.raises(BLOLSyntaxError, match="nesting depth"):
        parse(deep)


def test_fuzz_random_garbage_never_crashes_process() -> None:
    rng = random.Random(20261207)
    alphabet = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789{}[]():,.;="+- \n\t/@#'
    for _ in range(50):
        sample = "".join(rng.choice(alphabet) for _ in range(rng.randint(1, 120)))
        try:
            parse(sample)
        except (LexicalError, BLOLSyntaxError, VersionCompatibilityError, InvalidPropertyError):
            pass
