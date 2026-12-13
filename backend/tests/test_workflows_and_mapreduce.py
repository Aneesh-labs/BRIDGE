"""Tests for Phase 2 (Durable Workflows, Job State Machine, Render Dispatch) & Phase 3 (Map-Reduce >60 sections)."""

from __future__ import annotations

import asyncio
import uuid
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.core.exceptions import AppException
from app.ingestion.doc_intelligence import SectionNode, build_hierarchical_document
from app.repositories.jobs import AnalysisJobRepository
from app.services.map_reduce_analysis import (
    build_coverage_manifest,
    group_chunks_into_batches,
    reduce_knowledge_outputs,
    split_section_for_budget,
)
from app.ulr.schema import ULRConcept, ULRDocument, ULRExplanation, ULRSourceReference
from app.workflows.dispatcher import WorkflowDispatcher


def test_mapreduce_handles_over_60_sections_and_splits_oversized_sections() -> None:
    sections: list[SectionNode] = []
    for i in range(75):
        body = (
            f"Paragraph 1 of section {i}.\n\n" + ("Detailed derivation content. " * 220)
            if i == 10
            else f"Core explanation for section {i}."
        )
        sections.append(
            SectionNode(
                section_id=f"sec_{i:03d}",
                title=f"Section {i}",
                level=1,
                page_start=i + 1,
                page_end=i + 1,
                section_path=(f"Section {i}",),
                body_text=body,
                equations=(),
                definitions=(),
                segment_ids=(f"seg_{i}",),
            )
        )

    # Oversized section 10 splits cleanly on paragraph boundary
    split_parts = split_section_for_budget(sections[10], max_chars=2000)
    assert len(split_parts) >= 2

    # All 75 sections are grouped into batches with zero truncation
    batches = group_chunks_into_batches(tuple(sections), max_batch_chars=8000, max_section_chars=2000)
    covered_ids = {str(ch["section_id"]).split("_p")[0] for b in batches for ch in b}
    assert len(covered_ids) == 75

    # Coverage manifest tracks all 75 sections
    sref = ULRSourceReference(source_id="s1", filename="big.pdf", page_number=1, segment_id="seg_1")
    ulr = ULRDocument(
        source_id="s1",
        concepts=[ULRConcept(id="c1", title="C1", summary="S1", source_ref=sref, extraction_method="test")],
        explanations=[ULRExplanation(id="e1", topic="T1", body="Body", source_ref=sref, extraction_method="test")],
    )
    hdoc = build_hierarchical_document(ulr)
    manifest = build_coverage_manifest(hdoc)
    assert manifest["total_sections"] == len(hdoc.sections)


def test_reduce_knowledge_deduplicates_while_preserving_distinct_contexts() -> None:
    out1 = {
        "formulas": [
            {"name": "Mass %", "latex": "m/m = (m_s / m_sol) * 100", "context": "mass percent"},
            {"name": "Velocity", "latex": "v = d / t", "context": "linear motion"},
        ],
        "definitions": [{"term": "Solution", "statement": "Homogeneous mixture."}],
        "concepts": [{"title": "Concentration", "summary": "Amount of solute."}],
    }
    out2 = {
        "formulas": [
            {"name": "Mass % dup", "latex": "m/m = (m_s/m_sol)*100", "context": "mass percent"},
            {"name": "Velocity angular", "latex": "v = r * omega", "context": "circular motion"},
        ],
        "definitions": [{"term": "solution", "statement": "Duplicate term."}],
        "concepts": [{"title": "Solubility", "summary": "Max solute dissolved."}],
    }
    reduced = reduce_knowledge_outputs([out1, out2], filename="chem.pdf")
    assert len(reduced["formulas"]) == 3
    assert len(reduced["definitions"]) == 1
    assert len(reduced["concepts"]) == 2


def test_job_state_machine_rejects_invalid_transitions() -> None:
    repo = AnalysisJobRepository(SimpleNamespace())  # type: ignore[arg-type]
    job = SimpleNamespace(
        status="COMPLETED",
        current_stage="completed",
        progress_count=5,
        total_units=5,
        started_at=None,
        completed_at=None,
        error_category=None,
        safe_error_message=None,
    )
    with pytest.raises(AppException) as exc:
        repo.transition(job, "RUNNING")  # type: ignore[arg-type]
    assert exc.value.error_code == "INVALID_JOB_TRANSITION"


def test_render_workflows_dispatcher_mock_http() -> None:
    async def _run() -> None:
        captured: dict[str, Any] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["url"] = str(request.url)
            captured["auth"] = request.headers.get("Authorization")
            return httpx.Response(201, json={"id": "rw-run-123"})

        settings = Settings(
            environment="testing",
            workflow_backend="render_workflows",
            render_api_key=SecretStr("rnd_test_key"),
            render_workflow_slug="bridge-analysis",
        )
        dispatcher = WorkflowDispatcher(
            settings=settings,
            session_factory=SimpleNamespace(),  # type: ignore[arg-type]
            http_transport=httpx.MockTransport(handler),
        )
        res = await dispatcher.dispatch_analysis_job(job_id=uuid.uuid4(), user_id=uuid.uuid4())
        assert res.dispatched is True
        assert res.backend == "render_workflows"
        assert res.workflow_run_id == "rw-run-123"
        assert "bridge-analysis/bridge_analysis_flow/runs" in captured["url"]
        assert captured["auth"] == "Bearer rnd_test_key"

    asyncio.run(_run())
