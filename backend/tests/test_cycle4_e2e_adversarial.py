"""Stage 3 Cycle 4 end-to-end workflow and adversarial black-box tests."""

from __future__ import annotations

import asyncio
import uuid
from datetime import date, timedelta
from pathlib import Path

import pymupdf
import pytest

from app.bridge_language import (
    PermissionDeniedError,
    StoredMaterial,
    UnsupportedOperationError,
)
from app.bridge_language.models import ExplanationArtifact, QuizArtifact
from app.core.exceptions import AppException
from app.ingestion.extractors import PDFExtractor
from app.ingestion.segmentation import segment_blocks
from app.ingestion.validation import validate_upload
from app.services.assessment_service import AssessmentService
from app.services.context_retrieval import ContextRetrievalService
from app.services.learning_orchestrator import LearningOrchestrator
from app.services.local_storage import LocalObjectStorage
from app.services.revision_planner import RevisionPlanningService
from app.ulr.builder import build_ulr_from_segments
from app.ulr.validator import validate_ulr_document


def test_complete_end_to_end_learner_workflow(tmp_path: Path) -> None:
    user_id = uuid.uuid4()
    pdf_doc = pymupdf.open()
    p1 = pdf_doc.new_page()
    p1.insert_text((72, 72), "Entropy is defined as a measure of microstate multiplicity.\n\nS = k * ln(W)")
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()

    # 1. Validate & preserve original
    validated = validate_upload(
        filename="entropy.pdf",
        content_type="application/pdf",
        data=pdf_bytes,
        user_id=user_id,
    )
    storage = LocalObjectStorage(tmp_path)
    asyncio.run(storage.put_object(key=validated.storage_key, data=pdf_bytes, content_type=validated.media_type))
    assert asyncio.run(storage.get_object(key=validated.storage_key)) == pdf_bytes

    # 2. Extract -> Segment -> ULR -> Validate
    extraction = PDFExtractor().extract(pdf_bytes, filename=validated.original_filename)
    segments = segment_blocks(extraction.blocks, source_id="src_1", filename=validated.original_filename)
    ulr_doc = validate_ulr_document(
        build_ulr_from_segments(segments, source_id="src_1", extraction_method=extraction.extractor_name)
    )

    # 3. Context retrieval + BLOL EXPLAIN + QUIZ
    blol_src = (
        'blol "0.1"\n'
        'let exp = EXPLAIN "Entropy" { using: [material("src_1", pages: 1..1)], depth: intermediate }\n'
        "QUIZ exp { count: 2, types: [mcq, numerical] }\n"
    )
    orchestrator = LearningOrchestrator()
    res = orchestrator.run_blol_with_ulr_context(
        user_id=user_id,
        session_id="sess_1",
        blol_source=blol_src,
        query="entropy microstate",
        ulr_docs=[(user_id, ulr_doc)],
        permissions=frozenset({"ai:generate", "material:read", "assessment:create"}),
        capabilities=frozenset({"reasoning", "structured_json"}),
        materials=[
            StoredMaterial(
                material_id="src_1",
                owner_user_id=str(user_id),
                title="entropy.pdf",
                total_pages=1,
                page_texts={1: segments[0].text},
            )
        ],
    )
    assert len(res.retrieved_context.items) >= 1
    assert isinstance(res.blol_result.artifacts[0], ExplanationArtifact)
    quiz = res.blol_result.artifacts[1]
    assert isinstance(quiz, QuizArtifact)

    # 4. Submit answers & evaluate deterministically
    answers = {q.question_id: q.correct_answer for q in quiz.questions}
    eval_res = AssessmentService().evaluate_submission(quiz=quiz, answers=answers, user_id=user_id)
    assert eval_res.total_score == eval_res.max_score
    assert all(e.grading_method == "deterministic" for e in eval_res.evaluations)

    # 5. Build deterministic revision plan
    plan = RevisionPlanningService().build_plan(
        exam_date=date.today() + timedelta(days=5),
        concepts=["Entropy", "Second Law"],
        hours_per_day=2.0,
        priorities={"Entropy": 2},
    )
    assert len(plan.tasks) == 2
    assert plan.tasks[0].concept == "Entropy"


def test_adversarial_cross_user_context_isolation_and_bad_inputs() -> None:
    u1, u2 = uuid.uuid4(), uuid.uuid4()
    pdf_doc = pymupdf.open()
    pdf_doc.new_page().insert_text((72, 72), "Entropy is defined as disorder.")
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()

    extraction = PDFExtractor().extract(pdf_bytes, filename="u1.pdf")
    segs = segment_blocks(extraction.blocks, source_id="s1", filename="u1.pdf")
    ulr_u1 = build_ulr_from_segments(segs, source_id="s1", extraction_method=extraction.extractor_name)

    # User 2 cannot retrieve User 1's ULR context
    ctx_u2 = ContextRetrievalService().retrieve(
        user_id=u2,
        query="entropy",
        ulr_docs=[(u1, ulr_u1)],
    )
    assert len(ctx_u2.items) == 0

    # Impossible revision schedules rejected
    with pytest.raises(AppException):
        RevisionPlanningService().build_plan(
            exam_date=date.today() - timedelta(days=1),
            concepts=["Entropy"],
            hours_per_day=2.0,
        )
    with pytest.raises(AppException):
        RevisionPlanningService().build_plan(
            exam_date=date.today() + timedelta(days=5),
            concepts=[],
            hours_per_day=2.0,
        )

    # Unsupported BLOL operation & permission denial blocked
    orch = LearningOrchestrator()
    with pytest.raises(UnsupportedOperationError):
        orch.run_blol_with_ulr_context(
            user_id=u1,
            session_id="s1",
            blol_source='blol "0.1"\nDERIVE "Entropy"',
            query="entropy",
            ulr_docs=[],
            permissions=frozenset({"ai:generate", "math:compute"}),
            capabilities=frozenset({"reasoning", "symbolic_math"}),
        )
    with pytest.raises(PermissionDeniedError):
        orch.run_blol_with_ulr_context(
            user_id=u1,
            session_id="s1",
            blol_source='blol "0.1"\nQUIZ "Entropy" { count: 2 }',
            query="entropy",
            ulr_docs=[],
            permissions=frozenset({"ai:generate"}),
            capabilities=frozenset({"reasoning", "structured_json"}),
        )
