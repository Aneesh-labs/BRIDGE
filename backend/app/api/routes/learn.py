"""Authenticated learning operation routes (EXPLAIN, DEFINE, QUIZ, Assessment, History)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ...bridge_language.models import QuizArtifact
from ...core.config import Settings
from ...core.exceptions import AppException
from ...db.session import get_db_session
from ...repositories.domain import LearningArtifactRepository
from ...services.assessment_service import AssessmentService
from ...services.document_analysis_service import DocumentAnalysisService
from ...services.learning_api_service import LearningAPIService
from ...workflows import AnalysisJobService
from ..deps import get_app_settings, get_current_user_id

router = APIRouter(prefix="/learn", tags=["learn"])


class ExplainRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=200)
    depth: Literal["beginner", "intermediate", "advanced"] = "intermediate"
    style: Literal["conceptual", "intuitive", "formal"] = "conceptual"
    include_derivation: bool = False
    source_ids: list[uuid.UUID] | None = None


class DefineRequest(BaseModel):
    term: str = Field(min_length=1, max_length=150)
    formal: bool = False
    source_ids: list[uuid.UUID] | None = None


class QuizRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=200)
    count: int = Field(default=3, ge=1, le=10)
    difficulty: Literal["easy", "medium", "hard", "adaptive", "beginner", "intermediate", "advanced"] = "medium"
    source_ids: list[uuid.UUID] | None = None


class QuizSubmitRequest(BaseModel):
    answers: dict[str, str]


class AnalyzeNotesRequest(BaseModel):
    source_id: uuid.UUID


class PracticeSessionRequest(BaseModel):
    source_ids: list[uuid.UUID] = Field(min_length=1, max_length=3)
    count: int = Field(default=20, ge=1, le=50)


class AnalyzeSectionsRequest(BaseModel):
    source_id: uuid.UUID
    section_ids: list[str] | None = None
    max_sections: int = Field(default=6, ge=1, le=12)


class AnalysisJobCreateRequest(BaseModel):
    source_id: uuid.UUID
    operation_type: Literal["analyze_notes"] = "analyze_notes"
    force_regenerate: bool = False


class AnalysisJobResponse(BaseModel):
    job_id: uuid.UUID
    source_id: uuid.UUID
    operation_type: str
    status: str
    current_stage: str
    progress_count: int
    total_units: int
    coverage_manifest: dict[str, Any] = Field(default_factory=dict)
    result_artifacts: dict[str, Any] = Field(default_factory=dict)
    error_category: str | None = None
    safe_error_message: str | None = None
    retry_count: int
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None


class LearningArtifactResponse(BaseModel):
    artifact_id: uuid.UUID
    artifact_type: str
    content: dict[str, Any]
    perf: dict[str, Any] | None = None


class QuizEvaluationItem(BaseModel):
    question_id: str
    question_type: str
    is_correct: bool
    score: float
    max_score: float
    grading_method: str
    feedback: str


class QuizSubmitResponse(BaseModel):
    evaluation_id: uuid.UUID
    quiz_artifact_id: uuid.UUID
    total_score: float
    max_score: float
    accuracy_pct: float
    evaluated_at: datetime
    evaluations: list[QuizEvaluationItem]


class LearningHistoryItem(BaseModel):
    artifact_id: uuid.UUID
    artifact_type: str
    created_at: datetime
    content: dict[str, Any]


class LearningHistoryResponse(BaseModel):
    total_artifacts: int
    practice_attempts: int
    average_accuracy_pct: float | None
    items: list[LearningHistoryItem]


def _get_learning_service(
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
) -> LearningAPIService:
    return LearningAPIService(session=session, settings=settings)


def _get_analysis_service(
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
) -> DocumentAnalysisService:
    return DocumentAnalysisService(session=session, settings=settings)


@router.post("/explain", response_model=LearningArtifactResponse)
async def explain_concept(
    payload: ExplainRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: LearningAPIService = Depends(_get_learning_service),
) -> LearningArtifactResponse:
    art_id, artifact = await service.explain(
        user_id=user_id,
        topic=payload.topic.strip(),
        depth=payload.depth,
        style=payload.style,
        include_derivation=payload.include_derivation,
        source_ids=payload.source_ids,
    )
    return LearningArtifactResponse(
        artifact_id=art_id,
        artifact_type=artifact.artifact_type,
        content=artifact.model_dump(mode="json"),
    )


@router.post("/define", response_model=LearningArtifactResponse)
async def define_term(
    payload: DefineRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: LearningAPIService = Depends(_get_learning_service),
) -> LearningArtifactResponse:
    art_id, artifact = await service.define(
        user_id=user_id,
        term=payload.term.strip(),
        formal=payload.formal,
        source_ids=payload.source_ids,
    )
    return LearningArtifactResponse(
        artifact_id=art_id,
        artifact_type=artifact.artifact_type,
        content=artifact.model_dump(mode="json"),
    )


@router.post("/quiz", response_model=LearningArtifactResponse)
async def generate_quiz(
    payload: QuizRequest,
    request: Request,
    user_id: uuid.UUID = Depends(get_current_user_id),
    analysis_service: DocumentAnalysisService = Depends(_get_analysis_service),
) -> LearningArtifactResponse:
    art_id, artifact, perf = await analysis_service.generate_grounded_quiz(
        user_id=user_id,
        topic=payload.topic.strip(),
        count=payload.count,
        difficulty=payload.difficulty,
        source_ids=payload.source_ids,
        request_id=getattr(request.state, "request_id", None),
    )
    return LearningArtifactResponse(
        artifact_id=art_id,
        artifact_type=artifact.artifact_type,
        content=artifact.model_dump(mode="json"),
        perf=perf,
    )


@router.post("/analyze-notes", response_model=LearningArtifactResponse)
async def analyze_notes(
    payload: AnalyzeNotesRequest,
    request: Request,
    user_id: uuid.UUID = Depends(get_current_user_id),
    analysis_service: DocumentAnalysisService = Depends(_get_analysis_service),
) -> LearningArtifactResponse:
    res = await analysis_service.analyze_material_full(
        user_id=user_id,
        source_id=payload.source_id,
        request_id=getattr(request.state, "request_id", None),
    )
    return LearningArtifactResponse(
        artifact_id=uuid.UUID(res["summary_artifact_id"]),
        artifact_type="MaterialAnalysis",
        content=res,
        perf=res["perf"],
    )


def _get_job_service(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
) -> AnalysisJobService:
    db_mgr = getattr(request.app.state, "db_manager", None)
    if db_mgr is None:
        raise AppException("Database manager unavailable.", error_code="DB_UNAVAILABLE", status_code=503)
    return AnalysisJobService(
        session=session,
        session_factory=db_mgr.session_factory,
        settings=settings,
    )


def _to_job_response(job: Any) -> AnalysisJobResponse:
    return AnalysisJobResponse(
        job_id=job.id,
        source_id=job.source_id,
        operation_type=job.operation_type,
        status=job.status,
        current_stage=job.current_stage,
        progress_count=job.progress_count,
        total_units=job.total_units,
        coverage_manifest=job.coverage_manifest or {},
        result_artifacts=job.result_artifacts or {},
        error_category=job.error_category,
        safe_error_message=job.safe_error_message,
        retry_count=job.retry_count,
        created_at=job.created_at,
        updated_at=job.updated_at,
        completed_at=job.completed_at,
    )


@router.post("/analysis-jobs", response_model=AnalysisJobResponse, status_code=202)
async def create_analysis_job(
    payload: AnalysisJobCreateRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    job_service: AnalysisJobService = Depends(_get_job_service),
) -> AnalysisJobResponse:
    job = await job_service.start_or_get_job(
        user_id=user_id,
        source_id=payload.source_id,
        operation_type=payload.operation_type,
        force_regenerate=payload.force_regenerate,
    )
    return _to_job_response(job)


@router.get("/analysis-jobs", response_model=list[AnalysisJobResponse])
async def list_analysis_jobs(
    source_id: uuid.UUID | None = None,
    user_id: uuid.UUID = Depends(get_current_user_id),
    job_service: AnalysisJobService = Depends(_get_job_service),
) -> list[AnalysisJobResponse]:
    jobs = await job_service.list_jobs(user_id=user_id, source_id=source_id)
    return [_to_job_response(j) for j in jobs]


@router.get("/analysis-jobs/{job_id}", response_model=AnalysisJobResponse)
async def get_analysis_job(
    job_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    job_service: AnalysisJobService = Depends(_get_job_service),
) -> AnalysisJobResponse:
    job = await job_service.get_job(job_id=job_id, user_id=user_id)
    return _to_job_response(job)


@router.post("/analysis-jobs/{job_id}/retry", response_model=AnalysisJobResponse, status_code=202)
async def retry_analysis_job(
    job_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    job_service: AnalysisJobService = Depends(_get_job_service),
) -> AnalysisJobResponse:
    job = await job_service.retry_job(job_id=job_id, user_id=user_id)
    return _to_job_response(job)


@router.post("/analysis-jobs/{job_id}/cancel", response_model=AnalysisJobResponse)
async def cancel_analysis_job(
    job_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    job_service: AnalysisJobService = Depends(_get_job_service),
) -> AnalysisJobResponse:
    job = await job_service.cancel_job(job_id=job_id, user_id=user_id)
    return _to_job_response(job)


@router.post("/practice/session", response_model=LearningArtifactResponse)
async def start_practice_session(
    payload: PracticeSessionRequest,
    request: Request,
    user_id: uuid.UUID = Depends(get_current_user_id),
    analysis_service: DocumentAnalysisService = Depends(_get_analysis_service),
) -> LearningArtifactResponse:
    art_id, artifact, perf = await analysis_service.create_practice_session(
        user_id=user_id,
        source_ids=payload.source_ids,
        count=payload.count,
        request_id=getattr(request.state, "request_id", None),
    )
    return LearningArtifactResponse(
        artifact_id=art_id,
        artifact_type=artifact.artifact_type,
        content=artifact.model_dump(mode="json"),
        perf=perf,
    )


@router.post("/analyze-sections", response_model=LearningArtifactResponse)
async def analyze_sections(
    payload: AnalyzeSectionsRequest,
    request: Request,
    user_id: uuid.UUID = Depends(get_current_user_id),
    analysis_service: DocumentAnalysisService = Depends(_get_analysis_service),
) -> LearningArtifactResponse:
    res = await analysis_service.analyze_sections(
        user_id=user_id,
        source_id=payload.source_id,
        section_ids=payload.section_ids,
        max_sections=payload.max_sections,
        request_id=getattr(request.state, "request_id", None),
    )
    return LearningArtifactResponse(
        artifact_id=res.artifact_id,
        artifact_type=res.artifact_type,
        content=res.content,
        perf=res.perf,
    )


@router.post("/quiz/{quiz_artifact_id}/submit", response_model=QuizSubmitResponse)
async def submit_quiz(
    quiz_artifact_id: uuid.UUID,
    payload: QuizSubmitRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> QuizSubmitResponse:
    repo = LearningArtifactRepository(session)
    art = await repo.get_by_id_and_owner(quiz_artifact_id, user_id=user_id)
    if art.artifact_type != "QuizArtifact":
        raise AppException(
            "Referenced artifact is not a QuizArtifact.",
            error_code="INVALID_ARTIFACT_TYPE",
            status_code=400,
        )

    quiz = QuizArtifact.model_validate(art.content)
    result = AssessmentService().evaluate_submission(
        quiz=quiz,
        answers=payload.answers,
        user_id=user_id,
    )
    accuracy_pct = round((result.total_score / result.max_score) * 100.0, 1) if result.max_score > 0 else 0.0

    eval_payload = {
        "quiz_artifact_id": str(quiz_artifact_id),
        "quiz_id": result.quiz_id,
        "topic": getattr(quiz, "title", "") or getattr(quiz, "topic", ""),
        "total_score": result.total_score,
        "max_score": result.max_score,
        "accuracy_pct": accuracy_pct,
        "evaluated_at": result.evaluated_at.isoformat(),
        "evaluations": [
            {
                "question_id": e.question_id,
                "question_type": e.question_type,
                "is_correct": e.is_correct,
                "score": e.score,
                "max_score": e.max_score,
                "grading_method": e.grading_method,
                "feedback": e.feedback,
            }
            for e in result.evaluations
        ],
    }
    eval_art = await repo.create(
        user_id=user_id,
        session_id=art.session_id,
        artifact_type="AssessmentEvaluation",
        content=eval_payload,
        source_references=[{"artifact_id": str(quiz_artifact_id)}],
    )

    return QuizSubmitResponse(
        evaluation_id=eval_art.id,
        quiz_artifact_id=quiz_artifact_id,
        total_score=result.total_score,
        max_score=result.max_score,
        accuracy_pct=accuracy_pct,
        evaluated_at=result.evaluated_at,
        evaluations=[QuizEvaluationItem(**item) for item in eval_payload["evaluations"]],
    )


@router.get("/history", response_model=LearningHistoryResponse)
async def get_learning_history(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> LearningHistoryResponse:
    repo = LearningArtifactRepository(session)
    all_arts = await repo.list_by_owner(user_id=user_id, limit=50)
    learning_types = {"ExplanationArtifact", "DefinitionArtifact", "QuizArtifact", "AssessmentEvaluation"}

    items: list[LearningHistoryItem] = []
    accuracies: list[float] = []
    for art in all_arts:
        if art.artifact_type not in learning_types:
            continue
        items.append(
            LearningHistoryItem(
                artifact_id=art.id,
                artifact_type=art.artifact_type,
                created_at=art.created_at,
                content=art.content,
            )
        )
        if art.artifact_type == "AssessmentEvaluation" and isinstance(art.content, dict):
            acc = art.content.get("accuracy_pct")
            if isinstance(acc, (int, float)):
                accuracies.append(float(acc))

    avg_acc = round(sum(accuracies) / len(accuracies), 1) if accuracies else None
    return LearningHistoryResponse(
        total_artifacts=len(items),
        practice_attempts=len(accuracies),
        average_accuracy_pct=avg_acc,
        items=items,
    )
