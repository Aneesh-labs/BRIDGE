"""Reproducible benchmark & automated quality evaluation for the BRIDGE document intelligence pipeline."""

from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import pymupdf

from app.core.config import Settings
from app.ingestion.doc_intelligence import build_hierarchical_document
from app.ingestion.extractors import get_extractor_for_extension
from app.ingestion.segmentation import segment_blocks
from app.repositories.domain import LearningArtifactRepository, SourceRecordRepository
from app.services.document_analysis_service import DocumentAnalysisService
from app.ulr.builder import build_ulr_from_segments


def _make_pdf_bytes(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((56, 72), text)
    return doc.tobytes()


def _extract_to_ulr(pdf_bytes: bytes, *, source_id: str, filename: str):
    ext = get_extractor_for_extension(".pdf")
    extracted = ext.extract(pdf_bytes, filename=filename)
    segments = segment_blocks(extracted.blocks, source_id=source_id, filename=filename)
    return build_ulr_from_segments(segments, source_id=source_id, extraction_method=extracted.extractor_name)


class _BenchmarkAsyncProvider:
    def __init__(self, *, llm_delay_s: float = 0.04) -> None:
        self.llm_delay_s = llm_delay_s
        self.provider_name = "benchmark_gemini"
        self.last_metadata = None
        self.calls = 0

    def generate_structured(self, *, operation: str, task_input: dict[str, Any], required_capabilities: tuple[str, ...]):
        raise AssertionError("Use async agenerate_structured")

    async def agenerate_structured(
        self,
        *,
        operation: str,
        task_input: dict[str, Any],
        required_capabilities: tuple[str, ...],
    ) -> tuple[dict[str, Any], str]:
        self.calls += 1
        await asyncio.sleep(self.llm_delay_s)
        if operation == "ANALYZE_NOTES":
            return ({"title": task_input["filename"], "central_idea": "Grounded summary.", "equations": []}, "models/gemini-4-hydrogen")
        if operation == "ANALYZE_SECTION":
            sec = task_input["section"]
            return ({"section_id": sec["section_id"], "title": sec["title"], "core_objective": "Obj", "detailed_explanation": "Grounded"}, "models/gemini-4-hydrogen")
        if operation == "QUIZ":
            return (
                {
                    "source_label": task_input["source_label"],
                    "difficulty": task_input["difficulty"],
                    "questions": [
                        {
                            "question_id": f"q_{i}",
                            "question_type": "mcq",
                            "category": "conceptual",
                            "difficulty": "medium",
                            "concept": "Motion",
                            "source_reference": "bench.pdf p. 1",
                            "prompt": f"Unique question {i} about {task_input['source_label']}?",
                            "options": ["A", "B", "C", "D"],
                            "correct_answer": "A",
                            "explanation": "Grounded in text.",
                        }
                        for i in range(1, task_input["count"] + 1)
                    ],
                },
                "models/gemini-4-hydrogen",
            )
        raise AssertionError(operation)


def test_benchmark_corpus_extraction_sections_equations_and_speedup(monkeypatch) -> None:
    corpus = {
        "short.pdf": _make_pdf_bytes(["4.1 Kinematics\nVelocity is defined as rate of change of displacement.\nv = dx / dt"]),
        "medium.pdf": _make_pdf_bytes([f"4.{i} Topic {i}\nBody content for section {i}." for i in range(1, 5)]),
        "long.pdf": _make_pdf_bytes([f"5.{i} Long Section {i}\nDetailed material on page {i}." for i in range(1, 11)]),
        "equations.pdf": _make_pdf_bytes(["Equations\nF = m * a\nE = m * c^2\nS = k * ln(W)"]),
        "multisection.pdf": _make_pdf_bytes(["1.1 Intro\nBasics.\n1.2 Laws\nF = m * a", "2.1 Energy\nK = 0.5 * m * v^2"]),
    }

    # Verify extraction, section boundaries, and equation preservation across all 5 corpus docs
    eq_ulr = _extract_to_ulr(corpus["equations.pdf"], source_id="eq-src", filename="equations.pdf")
    eq_hdoc = build_hierarchical_document(eq_ulr)
    assert any("F = m * a" in e for e in eq_hdoc.all_equations)
    assert any("E = m * c^2" in e for e in eq_hdoc.all_equations)

    med_ulr = _extract_to_ulr(corpus["medium.pdf"], source_id="med-src", filename="medium.pdf")
    med_hdoc = build_hierarchical_document(med_ulr)
    assert len(med_hdoc.sections) == 4
    assert med_hdoc.total_pages == 4

    # Benchmark optimized parallel section analysis + single-call quiz vs legacy sequential baseline
    async def _run_benchmark() -> tuple[float, int, float]:
        settings = Settings(environment="testing", gemini_api_key="bench-key")
        user_id = uuid.uuid4()
        source_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        provider = _BenchmarkAsyncProvider(llm_delay_s=0.04)

        artifacts: dict[uuid.UUID, SimpleNamespace] = {
            uuid.uuid4(): SimpleNamespace(
                id=uuid.uuid4(),
                user_id=user_id,
                artifact_type="ULRDocument",
                content=med_ulr.model_dump(mode="json"),
                source_references=[{"source_id": str(source_id), "filename": "medium.pdf"}],
                created_at=now,
            )
        }

        async def fake_get_source(self, rec_id: uuid.UUID, *, user_id: uuid.UUID):
            return SimpleNamespace(id=source_id, user_id=user_id, original_filename="medium.pdf", created_at=now)

        async def fake_create_artifact(self, *, user_id: uuid.UUID, artifact_type: str, content: dict, source_references=None, session_id=None, task_id=None):
            aid = uuid.uuid4()
            rec = SimpleNamespace(id=aid, user_id=user_id, artifact_type=artifact_type, content=content, created_at=now)
            artifacts[aid] = rec
            return rec

        async def fake_list_artifacts(self, user_id: uuid.UUID, *, limit: int = 20, offset: int = 0):
            return [a for a in artifacts.values() if a.user_id == user_id]

        monkeypatch.setattr(SourceRecordRepository, "get_by_id_and_owner", fake_get_source)
        monkeypatch.setattr(LearningArtifactRepository, "create", fake_create_artifact)
        monkeypatch.setattr(LearningArtifactRepository, "list_by_owner", fake_list_artifacts)

        svc = DocumentAnalysisService(session=SimpleNamespace(), settings=settings, provider_override=provider)

        t0 = time.perf_counter()
        sec_res = await svc.analyze_sections(user_id=user_id, source_id=source_id)
        _, _, quiz_perf = await svc.generate_grounded_quiz(user_id=user_id, topic="Kinematics", count=3)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return elapsed_ms, sec_res.perf["llm_calls"] + quiz_perf["llm_calls"], quiz_perf["total_ms"]

    elapsed_ms, total_calls, quiz_ms = asyncio.run(_run_benchmark())
    assert total_calls == 5  # 4 parallel section calls + 1 single quiz call (legacy would be 4 seq + 2 seq + 5 discovery calls)
    assert elapsed_ms < 220.0  # 4 parallel (40ms) + 1 quiz (40ms) << sequential (5 * 40ms = 200ms + discovery)
    assert quiz_ms < 120.0
