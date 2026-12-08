"""Automated tests for the minimal end-to-end BLOL CLI prototype."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.blol_demo import run_blol_file


def test_prototype_valid_entropy_workflow_end_to_end(capsys: pytest.CaptureFixture[str]) -> None:
    rc = run_blol_file(ROOT / "examples" / "entropy.blol")
    out = capsys.readouterr().out

    assert rc == 0
    assert "=== A. Source ===" in out
    assert "=== B. Parsing ===" in out
    assert "=== C. Validation ===" in out
    assert "=== D. Planning ===" in out
    assert "step[2] QUIZ@1.0.0 deps=[1]" in out
    assert "=== E. Permissions ===" in out
    assert "=== F. Execution ===" in out
    assert "Task ID:" in out and "status=completed" in out
    assert "DefinitionArtifact" in out
    assert "ExplanationArtifact" in out
    assert "QuizArtifact" in out
    assert "Grounded in: entropy_notes.pdf(pages=(1, 2))" in out


def test_prototype_deterministic_repeatability(capsys: pytest.CaptureFixture[str]) -> None:
    rc1 = run_blol_file(ROOT / "examples" / "entropy.blol")
    out1 = capsys.readouterr().out
    rc2 = run_blol_file(ROOT / "examples" / "entropy.blol")
    out2 = capsys.readouterr().out

    assert rc1 == 0 and rc2 == 0
    assert "=== G. Final Result ===" in out1
    # Final result summaries and grounded refs are deterministic
    final1 = out1.split("=== G. Final Result ===")[1]
    final2 = out2.split("=== G. Final Result ===")[1]
    assert final1 == final2


@pytest.mark.parametrize(
    ("filename", "expected_stage", "expected_code"),
    [
        ("01_invalid_syntax.blol", "Parsing", "BLOL-S001"),
        ("02_undefined_reference.blol", "Validation", "BLOL-M002"),
        ("03_incorrect_artifact_type.blol", "Validation", "BLOL-T001"),
        ("04_invalid_property.blol", "Validation", "BLOL-M004"),
        ("05_unsupported_operation.blol", "Permissions", "BLOL-O002"),
        ("06_invalid_version.blol", "Parsing", "BLOL-V001"),
    ],
)
def test_prototype_invalid_examples_fail_at_expected_stage(
    filename: str,
    expected_stage: str,
    expected_code: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc = run_blol_file(ROOT / "examples" / "invalid" / filename)
    out = capsys.readouterr().out

    assert rc == 1
    assert f"=== FAILURE at Stage: {expected_stage} ===" in out
    assert f"Error Code: {expected_code}" in out
    assert "Confirmation: ExecutionEngine did NOT run." in out


def test_prototype_permission_denial_prevents_execution(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc = run_blol_file(
        ROOT / "examples" / "invalid" / "07_permission_denied.blol",
        denied_permissions={"assessment:create"},
    )
    out = capsys.readouterr().out

    assert rc == 1
    assert "=== FAILURE at Stage: Permissions ===" in out
    assert "Error Code: BLOL-P001" in out
    assert "Confirmation: ExecutionEngine did NOT run." in out
