"""Minimal CLI runner for executing and inspecting BLOL v0.1 programs.

Usage:
    python scripts/blol_demo.py examples/entropy.blol
    python scripts/blol_demo.py examples/invalid/07_permission_denied.blol --deny-permission assessment:create
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.bridge_language import (
    BLOLError,
    DeterministicFakeProvider,
    ExecutionContext,
    ExecutionEngine,
    ExecutionPlanner,
    InMemoryTestStorage,
    PermissionChecker,
    SemanticValidator,
    StoredMaterial,
    create_default_registry,
    parse,
    register_vertical_slice_handlers,
)
from app.bridge_language.models import LearningSession


DEFAULT_PERMISSIONS = {
    "ai:generate",
    "material:read",
    "assessment:create",
    "artifact:read",
}
DEFAULT_CAPABILITIES = {
    "reasoning",
    "structured_json",
    "symbolic_math",
}


def run_blol_file(
    file_path: Path,
    *,
    denied_permissions: set[str] | None = None,
) -> int:
    source = file_path.read_text(encoding="utf-8")

    print("=== A. Source ===")
    print(source.rstrip())
    print()

    registry = create_default_registry()
    register_vertical_slice_handlers(registry)

    # B. Parsing
    stage = "Parsing"
    try:
        ast = parse(source)
        print("=== B. Parsing ===")
        print(f"Status: PASS (version={ast.version}, statements={len(ast.statements)})")
        for idx, stmt in enumerate(ast.statements):
            bind_info = f"let {stmt.name} = " if hasattr(stmt, "name") else ""
            print(f"  [{idx}] {bind_info}{stmt.operation.op_name}(args={len(stmt.operation.args)}, props={len(stmt.operation.properties)})")
        print()

        # C. Validation
        stage = "Validation"
        typed_prog = SemanticValidator(registry).validate(ast)
        print("=== C. Validation ===")
        print("Status: PASS")
        print(
            "Bindings: "
            + (
                ", ".join(f"{k}: {v.describe()}" for k, v in typed_prog.bindings.items())
                if typed_prog.bindings
                else "(none)"
            )
        )
        for idx, stmt in enumerate(typed_prog.statements):
            print(f"  [{idx}] {stmt.operation.op_name} -> {stmt.operation.output_type.describe()}")
        print()

        # D. Planning
        stage = "Planning"
        plan = ExecutionPlanner(registry).plan(typed_prog, source=source)
        print("=== D. Planning ===")
        print(f"Plan ID: {plan.plan_id} (steps={len(plan.steps)})")
        for step in plan.steps:
            deps = list(step.depends_on_steps) if step.depends_on_steps else []
            print(f"  step[{step.step_index}] {step.op_name}@{step.op_version} deps={deps} out={step.output_type.describe()}")
        print()

        # E. Permissions
        stage = "Permissions"
        perms = frozenset(DEFAULT_PERMISSIONS - (denied_permissions or set()))
        caps = frozenset(DEFAULT_CAPABILITIES)
        ctx = ExecutionContext(
            user_id="demo_user",
            session_id="demo_sess",
            permissions=perms,
            available_capabilities=caps,
            correlation_id="demo_corr",
        )
        print("=== E. Permissions ===")
        print(f"Required permissions: {sorted(plan.required_permissions)}")
        print(f"Required capabilities: {sorted(plan.required_capabilities)}")
        PermissionChecker(registry).check(plan, ctx)
        print("Status: PASS")
        print()

        # F. Execution
        stage = "Execution"
        storage = InMemoryTestStorage()
        storage.create_session(LearningSession(session_id="demo_sess", user_id="demo_user"))
        storage.add_test_material(
            StoredMaterial(
                material_id="entropy_notes.pdf",
                owner_user_id="demo_user",
                title="Thermodynamics Lecture Notes",
                total_pages=4,
                page_texts={
                    1: "Entropy S is a state function measuring disorder and microstate multiplicity.",
                    2: "Second Law: dS >= dQ/T for an isolated system.",
                },
            )
        )
        provider = DeterministicFakeProvider()
        engine = ExecutionEngine(registry, storage, provider)
        result = engine.execute(plan, ctx)

        print("=== F. Execution ===")
        print(f"Task ID: {result.task.task_id} (status={result.task.status})")
        for idx, art in enumerate(result.artifacts):
            inv = result.invocations[idx]
            print(
                f"  step[{idx}] {plan.steps[idx].op_name} -> {art.artifact_type} "
                f"(id={art.artifact_id}, provider={inv.provider}, model={inv.model_id})"
            )
        print()

        # G. Final Result
        print("=== G. Final Result ===")
        for art in result.artifacts:
            summary = getattr(art, "summary", None) or getattr(art, "definition", None) or f"{len(getattr(art, 'questions', ()))} questions generated"
            print(f"- [{art.artifact_type}] {summary}")
            if art.source_refs:
                refs = ", ".join(f"{r.material_id}(pages={r.pages})" for r in art.source_refs)
                print(f"  Grounded in: {refs}")
        return 0

    except BLOLError as exc:
        print(f"=== FAILURE at Stage: {stage} ===")
        print(f"Error Code: {exc.code}")
        print(f"Category:   {exc.category}")
        print("Structured Error:")
        print(json.dumps(exc.to_dict(), indent=2))
        if stage != "Execution":
            print("Confirmation: ExecutionEngine did NOT run.")
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a BLOL v0.1 program via the minimal prototype CLI.")
    parser.add_argument("file", type=Path, help="Path to the .blol file to execute.")
    parser.add_argument(
        "--deny-permission",
        action="append",
        default=[],
        help="Simulate a missing permission (can be specified multiple times).",
    )
    args = parser.parse_args(argv)
    return run_blol_file(args.file, denied_permissions=set(args.deny_permission))


if __name__ == "__main__":
    raise SystemExit(main())
