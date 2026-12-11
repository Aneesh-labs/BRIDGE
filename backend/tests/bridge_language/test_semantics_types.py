"""Tests for BLOL semantic validation and static type system."""

from __future__ import annotations

import pytest

from app.bridge_language import (
    InvalidPropertyError,
    MissingArgumentError,
    SemanticError,
    SemanticValidator,
    TypeMismatchError,
    UnknownIdentifierError,
    UnknownOperationError,
    create_default_registry,
    parse,
)
from app.bridge_language.types import (
    EXPLANATION_ARTIFACT,
    QUIZ_ARTIFACT,
    make_handle,
)


def _validate(src: str):
    reg = create_default_registry()
    ast = parse(src)
    return SemanticValidator(reg).validate(ast)


def test_type_inference_and_artifact_vs_handle_distinction() -> None:
    # Concrete ExplanationArtifact is NOT a subtype of ArtifactHandle<ExplanationArtifact>
    handle_t = make_handle(EXPLANATION_ARTIFACT)
    assert not EXPLANATION_ARTIFACT.is_compatible_with(handle_t)
    assert handle_t.is_compatible_with(make_handle("AnyArtifact"))

    typed = _validate(
        'blol "0.1"\n'
        'let exp = EXPLAIN concept("physics:inertia") { depth: advanced }\n'
        "let q = QUIZ exp { count: 4, types: [mcq, numerical] }\n"
    )
    assert typed.bindings["exp"] == EXPLANATION_ARTIFACT
    assert typed.bindings["q"] == QUIZ_ARTIFACT


def test_semantic_rejects_unknown_operation_and_properties() -> None:
    with pytest.raises(UnknownOperationError):
        _validate('blol "0.1"\nTRANSLATE "Hello"')

    with pytest.raises(InvalidPropertyError):
        _validate('blol "0.1"\nEXPLAIN "Heat" { model: "gemini-pro" }')


def test_semantic_rejects_missing_required_args_and_props() -> None:
    with pytest.raises(MissingArgumentError):
        _validate('blol "0.1"\nEXPLAIN { depth: advanced }')

    with pytest.raises(MissingArgumentError):
        _validate('blol "0.1"\nEVALUATE assessment("a_1") {}')


def test_semantic_rejects_forward_undefined_and_duplicate_bindings() -> None:
    with pytest.raises(UnknownIdentifierError):
        _validate('blol "0.1"\nQUIZ missing_var { count: 3 }')

    with pytest.raises(SemanticError, match="Duplicate binding"):
        _validate('blol "0.1"\nlet x = EXPLAIN "A"\nlet x = DEFINE "B"')


def test_semantic_rejects_type_and_boundary_violations() -> None:
    # Invalid enum value
    with pytest.raises(TypeMismatchError):
        _validate('blol "0.1"\nEXPLAIN "A" { depth: ultra_hard }')

    # Quiz count out of bounds (max 50)
    with pytest.raises(TypeMismatchError):
        _validate('blol "0.1"\nQUIZ "A" { count: 100 }')

    # Invalid reversed range
    with pytest.raises(SemanticError, match="start must be <= end"):
        _validate('blol "0.1"\nEXPLAIN "A" { using: [material("doc.pdf", pages: 10..2)] }')

    # COMPARE requires >= 2 targets
    with pytest.raises(SemanticError, match="at least 2"):
        _validate('blol "0.1"\nCOMPARE ["OnlyOne"]')

    # Passing a DefinitionArtifact into QUIZ (which does not accept DefinitionArtifact)
    with pytest.raises(TypeMismatchError):
        _validate('blol "0.1"\nlet d = DEFINE "Entropy"\nQUIZ d { count: 2 }')
