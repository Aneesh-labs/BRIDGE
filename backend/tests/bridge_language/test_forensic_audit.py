"""Forensic audit tests: boundaries, lifecycle, adversarial security, and BUG-003/004/005 regressions."""

from __future__ import annotations

import pytest

from app.bridge_language import (
    BLOLSyntaxError,
    DeterministicFakeProvider,
    ExecutionContext,
    ExecutionEngine,
    InMemoryTestStorage,
    InvalidPropertyError,
    LexicalError,
    SemanticError,
    SemanticValidator,
    StorageError,
    TypeMismatchError,
    UnsupportedOperationError,
    compile_blol,
    create_default_registry,
    parse,
    register_vertical_slice_handlers,
)
from app.bridge_language.lexer import MAX_NESTING_DEPTH, MAX_SOURCE_BYTES, MAX_STATEMENTS
from app.bridge_language.models import LearningSession, LearningTask


def test_phase_b_exact_resource_boundaries() -> None:
    header = 'blol "0.1"\nEXPLAIN "'
    suffix = '"'
    pad_exact = MAX_SOURCE_BYTES - len(header.encode("utf-8")) - len(suffix.encode("utf-8"))
    exact_src = header + ("a" * pad_exact) + suffix
    assert len(exact_src.encode("utf-8")) == MAX_SOURCE_BYTES
    assert parse(exact_src).version == "0.1"

    over_src = header + ("a" * (pad_exact + 1)) + suffix
    assert len(over_src.encode("utf-8")) == MAX_SOURCE_BYTES + 1
    with pytest.raises(LexicalError, match="maximum allowed size"):
        parse(over_src)

    # Statement count boundary: 50 passes, 51 fails
    stmts_50 = 'blol "0.1"\n' + "\n".join('DEFINE "X"' for _ in range(MAX_STATEMENTS))
    assert len(parse(stmts_50).statements) == MAX_STATEMENTS
    stmts_51 = 'blol "0.1"\n' + "\n".join('DEFINE "X"' for _ in range(MAX_STATEMENTS + 1))
    with pytest.raises(BLOLSyntaxError, match="maximum of 50"):
        parse(stmts_51)

    # Nesting depth boundary: 16 passes, 17 fails
    # Operation prop is depth 1; 15 nested lists => max depth 16
    depth_16 = 'blol "0.1"\nEXPLAIN "T" { include: ' + ("[" * 15) + "examples" + ("]" * 15) + " }"
    assert len(parse(depth_16).statements) == 1
    depth_17 = 'blol "0.1"\nEXPLAIN "T" { include: ' + ("[" * 16) + "examples" + ("]" * 16) + " }"
    with pytest.raises(BLOLSyntaxError, match="nesting depth"):
        parse(depth_17)


@pytest.mark.parametrize(
    "bad_src",
    [
        'blol "0.1"\nblol "0.1"\nEXPLAIN "A"',
        'foo\nblol "0.1"\nEXPLAIN "A"',
        "blol '0.1'\nEXPLAIN \"A\"",
        'blol "0.1"\n/* unterminated comment',
        'blol "0.1"\n/* outer /* inner */ still_outer */\nEXPLAIN "A"',
    ],
)
def test_phase_b_headers_and_comment_edge_cases(bad_src: str) -> None:
    with pytest.raises((LexicalError, BLOLSyntaxError)):
        parse(bad_src)


def test_phase_b_valid_comments_and_comment_strings() -> None:
    src = (
        "// leading comment\n"
        'blol "0.1" /* empty */ /**/\n'
        'EXPLAIN "/* not a comment // still string */" {\n'
        "  depth: /* inline */ advanced\n"
        "} // trailing comment"
    )
    prog = parse(src)
    assert prog.statements[0].operation.args[0].value == "/* not a comment // still string */"  # type: ignore[union-attr]


def test_phase_c_bug_004_ref_options_and_symbolic_targets_rejected() -> None:
    reg = create_default_registry()
    # Unknown option on material(...)
    with pytest.raises(InvalidPropertyError, match="Unknown option"):
        SemanticValidator(reg).validate(
            parse('blol "0.1"\nEXPLAIN "A" { using: [material("m1", secret_flag: true)] }')
        )
    # Symbolic target on material(...) rejected
    with pytest.raises(SemanticError, match="requires a string ID"):
        SemanticValidator(reg).validate(
            parse('blol "0.1"\nEXPLAIN "A" { using: [material(current)] }')
        )


@pytest.mark.parametrize(
    "src",
    [
        'blol "0.1"\nDERIVE "Euler-Lagrange"',
        'blol "0.1"\nSOLVE "x + 1 = 2"',
        'blol "0.1"\nCOMPARE ["A", "B"]',
        'blol "0.1"\nSUMMARISE material("m1")',
        'blol "0.1"\nASSESS concept("c1")',
        'blol "0.1"\nEVALUATE assessment("a1") { responses: { q1: "A" } }',
        'blol "0.1"\nREVISE [concept("c1")]',
        'blol "0.1"\nPLAN "Exam"',
        'blol "0.1"\nVISUALISE "sin(x)"',
    ],
)
def test_phase_d_all_nine_unimplemented_operations_rejected(src: str) -> None:
    reg = create_default_registry()
    register_vertical_slice_handlers(reg)
    storage = InMemoryTestStorage()
    storage.create_session(LearningSession(session_id="s1", user_id="u1"))
    engine = ExecutionEngine(reg, storage, DeterministicFakeProvider())
    ctx = ExecutionContext(
        user_id="u1",
        session_id="s1",
        permissions=frozenset({"ai:generate", "math:compute", "material:read", "assessment:create", "assessment:evaluate", "learner:read"}),
        available_capabilities=frozenset({"reasoning", "structured_json", "symbolic_math"}),
    )
    plan = compile_blol(src, registry=reg)
    with pytest.raises(UnsupportedOperationError):
        engine.execute(plan, ctx)


def test_phase_f_bug_003_task_lifecycle_transitions() -> None:
    storage = InMemoryTestStorage()
    storage.create_session(LearningSession(session_id="s1", user_id="u1"))
    task = storage.create_task(
        LearningTask(
            task_id="t1",
            session_id="s1",
            user_id="u1",
            plan_id="p1",
            blol_source_hash="abc",
            status="pending",
        )
    )
    assert task.status == "pending"
    running = storage.update_task_status("t1", user_id="u1", status="running")
    assert running.status == "running"
    completed = storage.update_task_status("t1", user_id="u1", status="completed")
    assert completed.status == "completed"

    # Terminal state cannot transition back to running or failed
    with pytest.raises(StorageError, match="Invalid task state transition"):
        storage.update_task_status("t1", user_id="u1", status="running")
    with pytest.raises(StorageError, match="Invalid task state transition"):
        storage.update_task_status("t1", user_id="u1", status="bogus")


def test_phase_c_bug_005_runtime_artifact_handle_type_mismatch() -> None:
    reg = create_default_registry()
    register_vertical_slice_handlers(reg)
    storage = InMemoryTestStorage()
    storage.create_session(LearningSession(session_id="s1", user_id="u1"))
    engine = ExecutionEngine(reg, storage, DeterministicFakeProvider())
    ctx = ExecutionContext(
        user_id="u1",
        session_id="s1",
        permissions=frozenset({"ai:generate", "assessment:create", "artifact:read"}),
        available_capabilities=frozenset({"reasoning", "structured_json"}),
    )

    # Create a DefinitionArtifact first
    res_def = engine.execute(compile_blol('blol "0.1"\nDEFINE "Entropy"', registry=reg), ctx)
    def_id = res_def.artifacts[0].artifact_id

    # Passing artifact(def_id) into QUIZ (which expects ExplanationArtifact or SummaryArtifact) must fail
    quiz_plan = compile_blol(f'blol "0.1"\nQUIZ artifact("{def_id}") {{ count: 2 }}', registry=reg)
    with pytest.raises(TypeMismatchError, match="cannot accept artifact"):
        engine.execute(quiz_plan, ctx)


def test_phase_g_partial_workflow_failure_records_failed_event() -> None:
    class SecondStepFailingProvider(DeterministicFakeProvider):
        def generate_structured(self, *, operation, task_input, required_capabilities):
            if operation == "QUIZ":
                raise RuntimeError("boom")
            return super().generate_structured(
                operation=operation,
                task_input=task_input,
                required_capabilities=required_capabilities,
            )

    reg = create_default_registry()
    register_vertical_slice_handlers(reg)
    storage = InMemoryTestStorage()
    storage.create_session(LearningSession(session_id="s1", user_id="u1"))
    engine = ExecutionEngine(reg, storage, SecondStepFailingProvider())
    ctx = ExecutionContext(
        user_id="u1",
        session_id="s1",
        permissions=frozenset({"ai:generate", "assessment:create"}),
        available_capabilities=frozenset({"reasoning", "structured_json"}),
    )

    plan = compile_blol(
        'blol "0.1"\nlet e = EXPLAIN "Optics"\nQUIZ e { count: 2 }',
        registry=reg,
    )
    with pytest.raises(Exception):
        engine.execute(plan, ctx)

    # Step 1 artifact persisted; task marked failed; failed event recorded
    assert len(storage._artifacts) == 1
    assert any(t.status == "failed" for t in storage._tasks.values())
    assert any(e.event_type == "operation_failed" for e in storage._events.values())
