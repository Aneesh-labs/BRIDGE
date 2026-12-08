"""Executable BLOL Stage 2 health-check script.

Reports real PASS, FAIL, or NOT IMPLEMENTED status without printing secrets.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def main() -> int:
    results: list[tuple[str, str, str]] = []

    def record(name: str, status: str, detail: str = "") -> None:
        results.append((name, status, detail))

    try:
        from app.bridge_language import (
            DeterministicFakeProvider,
            ExecutionContext,
            ExecutionEngine,
            InMemoryTestStorage,
            SUPPORTED_BLOL_VERSION,
            SemanticValidator,
            UnsupportedOperationError,
            compile_blol,
            create_default_registry,
            parse,
            register_vertical_slice_handlers,
            tokenize,
        )
        from app.bridge_language.models import LearningSession
        from app.bridge_language.planner import ExecutionPlanner, PermissionChecker

        record("Language package import", "PASS", f"version={SUPPORTED_BLOL_VERSION}")
    except Exception as exc:
        record("Language package import", "FAIL", str(exc))
        _print_report(results)
        return 1

    sample = (
        'blol "0.1"\n'
        'let exp = EXPLAIN concept("physics:newton_second_law") {\n'
        "  depth: advanced\n"
        "  include: [derivation, examples]\n"
        "}\n"
        "QUIZ exp {\n"
        "  count: 3\n"
        "  types: [mcq, numerical]\n"
        "}\n"
    )

    try:
        tokens = tokenize(sample)
        record("Lexer", "PASS", f"{len(tokens)} tokens")
    except Exception as exc:
        record("Lexer", "FAIL", str(exc))

    try:
        ast = parse(sample)
        record("Parser & AST", "PASS", f"{len(ast.statements)} statements")
    except Exception as exc:
        record("Parser & AST", "FAIL", str(exc))
        ast = None

    registry = create_default_registry()
    register_vertical_slice_handlers(registry)
    ops = registry.list_operations()
    impl_ops = [op.op_id for op in ops if registry.is_implemented(op.op_id)]
    unimpl_ops = [op.op_id for op in ops if not registry.is_implemented(op.op_id)]
    record(
        "Operation Registry",
        "PASS",
        f"total={len(ops)}, implemented={impl_ops}, unimplemented={len(unimpl_ops)}",
    )

    typed_prog = None
    if ast is not None:
        try:
            typed_prog = SemanticValidator(registry).validate(ast)
            record("Semantic Validation & Type Resolution", "PASS", f"bindings={list(typed_prog.bindings)}")
        except Exception as exc:
            record("Semantic Validation & Type Resolution", "FAIL", str(exc))

    plan = None
    if typed_prog is not None:
        try:
            plan = ExecutionPlanner(registry).plan(typed_prog, source=sample)
            record("Execution Plan Generation", "PASS", f"steps={len(plan.steps)}")
        except Exception as exc:
            record("Execution Plan Generation", "FAIL", str(exc))

    storage = InMemoryTestStorage()
    provider = DeterministicFakeProvider()
    ctx = ExecutionContext(
        user_id="health_user",
        session_id="health_sess",
        permissions=frozenset({"ai:generate", "assessment:create"}),
        available_capabilities=frozenset({"reasoning", "structured_json"}),
    )
    storage.create_session(LearningSession(session_id="health_sess", user_id="health_user"))

    if plan is not None:
        try:
            PermissionChecker(registry).check(plan, ctx)
            record("Permission & Capability Checks", "PASS")
        except Exception as exc:
            record("Permission & Capability Checks", "FAIL", str(exc))

        try:
            engine = ExecutionEngine(registry, storage, provider)
            res = engine.execute(plan, ctx)
            record(
                "Vertical Slice Execution (EXPLAIN + QUIZ)",
                "PASS",
                f"artifacts={len(res.artifacts)}, events={len(res.events)}",
            )
        except Exception as exc:
            record("Vertical Slice Execution (EXPLAIN + QUIZ)", "FAIL", str(exc))

    try:
        define_plan = compile_blol('blol "0.1"\nDEFINE "Entropy" { formal: true }', registry=registry)
        res_def = ExecutionEngine(registry, storage, provider).execute(define_plan, ctx)
        record("DEFINE Handler", "PASS", f"artifact={res_def.artifacts[0].artifact_type}")
    except Exception as exc:
        record("DEFINE Handler", "FAIL", str(exc))

    try:
        unimpl_plan = compile_blol('blol "0.1"\nDERIVE "Euler-Lagrange"', registry=registry)
        try:
            ExecutionEngine(registry, storage, provider).execute(unimpl_plan, ctx)
            record("Unimplemented Op Rejection", "FAIL", "Expected UnsupportedOperationError")
        except UnsupportedOperationError:
            record("Unimplemented Op Rejection", "PASS", "DERIVE cleanly rejected")
    except Exception as exc:
        record("Unimplemented Op Rejection", "FAIL", str(exc))

    _print_report(results)
    failed = any(status == "FAIL" for _, status, _ in results)
    return 1 if failed else 0


def _print_report(results: list[tuple[str, str, str]]) -> None:
    print("BLOL Stage 2 Health Check")
    print("=" * 60)
    for name, status, detail in results:
        suffix = f" ({detail})" if detail else ""
        print(f"[{status:^6}] {name}{suffix}")


if __name__ == "__main__":
    raise SystemExit(main())
