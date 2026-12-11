"""Tests for OperationRegistry, ExecutionPlanner, ExecutionPlan immutability, and PermissionChecker."""

from __future__ import annotations

import dataclasses

import pytest

from app.bridge_language import (
    CapabilityUnavailableError,
    ExecutionContext,
    ExecutionPlanner,
    PermissionChecker,
    PermissionDeniedError,
    SemanticError,
    SemanticValidator,
    UnsupportedOperationError,
    create_default_registry,
    parse,
    register_vertical_slice_handlers,
)


def test_registry_has_all_twelve_operations_and_blocks_duplicates() -> None:
    reg = create_default_registry()
    op_ids = {op.op_id for op in reg.list_operations()}
    assert op_ids == {
        "EXPLAIN",
        "DEFINE",
        "DERIVE",
        "SOLVE",
        "COMPARE",
        "SUMMARISE",
        "QUIZ",
        "ASSESS",
        "EVALUATE",
        "REVISE",
        "PLAN",
        "VISUALISE",
    }
    with pytest.raises(SemanticError, match="Duplicate operation"):
        reg.register(reg.get_spec("EXPLAIN"))


def test_execution_plan_is_immutable_and_tracks_dependencies() -> None:
    reg = create_default_registry()
    src = (
        'blol "0.1"\n'
        'let e = EXPLAIN "Optics" { using: [material("m_1", pages: 1..3)] }\n'
        "QUIZ e { count: 3 }\n"
    )
    typed = SemanticValidator(reg).validate(parse(src))
    plan = ExecutionPlanner(reg).plan(typed, source=src)

    assert len(plan.steps) == 2
    assert plan.steps[0].depends_on_steps == ()
    assert plan.steps[1].depends_on_steps == (0,)
    assert "material:read" in plan.required_permissions
    assert "assessment:create" in plan.required_permissions

    # Plan and its nested mappings must be immutable
    with pytest.raises(dataclasses.FrozenInstanceError):
        plan.plan_id = "tampered"  # type: ignore[misc]
    with pytest.raises(TypeError):
        plan.steps[0].properties["depth"] = "hacked"  # type: ignore[index]


def test_planner_rejects_unvalidated_ast() -> None:
    reg = create_default_registry()
    raw_ast = parse('blol "0.1"\nEXPLAIN "Optics"')
    with pytest.raises(SemanticError, match="unvalidated AST"):
        ExecutionPlanner(reg).plan(raw_ast)  # type: ignore[arg-type]


def test_permission_checker_enforces_implemented_perms_and_caps() -> None:
    reg = create_default_registry()
    register_vertical_slice_handlers(reg)

    # Unimplemented op rejected
    unimpl_plan = ExecutionPlanner(reg).plan(
        SemanticValidator(reg).validate(parse('blol "0.1"\nSOLVE "x + 1 = 2"'))
    )
    ctx_full = ExecutionContext(
        user_id="u1",
        session_id="s1",
        permissions=frozenset({"ai:generate", "assessment:create", "math:compute"}),
        available_capabilities=frozenset({"reasoning", "structured_json", "symbolic_math"}),
    )
    with pytest.raises(UnsupportedOperationError):
        PermissionChecker(reg).check(unimpl_plan, ctx_full)

    # Missing permission rejected
    quiz_plan = ExecutionPlanner(reg).plan(
        SemanticValidator(reg).validate(parse('blol "0.1"\nQUIZ "Optics" { count: 3 }'))
    )
    ctx_no_assess = ExecutionContext(
        user_id="u1",
        session_id="s1",
        permissions=frozenset({"ai:generate"}),
        available_capabilities=frozenset({"reasoning", "structured_json"}),
    )
    with pytest.raises(PermissionDeniedError):
        PermissionChecker(reg).check(quiz_plan, ctx_no_assess)

    # Missing capability rejected
    ctx_no_json = ExecutionContext(
        user_id="u1",
        session_id="s1",
        permissions=frozenset({"ai:generate", "assessment:create"}),
        available_capabilities=frozenset({"reasoning"}),
    )
    with pytest.raises(CapabilityUnavailableError):
        PermissionChecker(reg).check(quiz_plan, ctx_no_json)
