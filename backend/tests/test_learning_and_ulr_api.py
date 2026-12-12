"""Tests for ULR inspection, BLOL learning operations, assessment, revision, and AI status APIs."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api.routes.learn import _get_analysis_service, _get_learning_service
from app.bridge_language.providers import DeterministicFakeProvider
from app.core.config import Settings
from app.core.security import create_access_token
from app.db.session import get_db_session
from app.main import create_app
from app.repositories.domain import (
    LearningArtifactRepository,
    LearningSessionRepository,
    SourceRecordRepository,
)
from app.services.document_analysis_service import DocumentAnalysisService
from app.services.learning_api_service import LearningAPIService
from app.ulr.schema import (
    ULRConcept,
    ULRDefinition,
    ULRDocument,
    ULREquation,
    ULRSourceReference,
)


def _auth_headers(settings: Settings, user_id: uuid.UUID) -> dict[str, str]:
    token = create_access_token(
        user_id=user_id,
        email="student@bridge.edu",
        secret_key=settings.jwt_secret_key.get_secret_value(),
    )
    return {"Authorization": f"Bearer {token}"}


def _sample_ulr(source_id: uuid.UUID) -> ULRDocument:
    ref = ULRSourceReference(
        source_id=str(source_id),
        filename="motion.pdf",
        page_number=1,
        section_path=("Kinematics",),
        segment_id="seg_1",
    )
    return ULRDocument(
        source_id=str(source_id),
        concepts=(
            ULRConcept(
                id="c_1",
                source_ref=ref,
                extraction_method="test",
                title="Newton's Second Law",
                summary="Force equals mass times acceleration.",
            ),
        ),
        definitions=(
            ULRDefinition(
                id="d_1",
                source_ref=ref,
                extraction_method="test",
                term="Acceleration",
                statement="Rate of change of velocity with respect to time.",
            ),
        ),
        equations=(
            ULREquation(
                id="eq_1",
                source_ref=ref,
                extraction_method="test",
                expression="F = m * a",
                context="Classical mechanics",
            ),
        ),
    )


def test_ulr_inspection_and_concept_search(monkeypatch) -> None:
    settings = Settings(environment="testing")
    app = create_app(settings)
    user_id = uuid.uuid4()
    source_id = uuid.uuid4()
    ulr_doc = _sample_ulr(source_id)

    async def fake_get_source(self, rec_id: uuid.UUID, *, user_id: uuid.UUID):
        return SimpleNamespace(
            id=source_id,
            user_id=user_id,
            original_filename="motion.pdf",
            media_type="application/pdf",
            file_size=1024,
            processing_status="completed",
            created_at=datetime.now(timezone.utc),
        )

    async def fake_list_artifacts(self, user_id: uuid.UUID, *, limit: int = 20, offset: int = 0):
        return [
            SimpleNamespace(
                id=uuid.uuid4(),
                user_id=user_id,
                artifact_type="ULRDocument",
                content=ulr_doc.model_dump(mode="json"),
                source_references=[{"source_id": str(source_id), "filename": "motion.pdf"}],
                created_at=datetime.now(timezone.utc),
            ),
            SimpleNamespace(
                id=uuid.uuid4(),
                user_id=user_id,
                artifact_type="MaterialKnowledge",
                content={
                    "source_id": str(source_id),
                    "filename": "motion.pdf",
                    "formulas": [{"name": "Newton's Second Law", "latex": "F = ma", "variables": ["F", "m", "a"], "context": "Classical mechanics"}],
                    "definitions": [{"term": "Acceleration", "statement": "Rate of change of velocity."}],
                    "concepts": [{"title": "Newton's Second Law", "summary": "Force equals mass times acceleration."}],
                },
                source_references=[{"source_id": str(source_id), "filename": "motion.pdf"}],
                created_at=datetime.now(timezone.utc),
            ),
        ]

    monkeypatch.setattr(SourceRecordRepository, "get_by_id_and_owner", fake_get_source)
    monkeypatch.setattr(LearningArtifactRepository, "list_by_owner", fake_list_artifacts)

    async def _fake_session():
        yield SimpleNamespace()

    app.dependency_overrides[get_db_session] = _fake_session
    client = TestClient(app)
    headers = _auth_headers(settings, user_id)

    res_ulr = client.get(f"/api/v1/materials/{source_id}/ulr", headers=headers)
    assert res_ulr.status_code == 200
    assert res_ulr.json()["summary"]["concept_count"] == 1
    assert res_ulr.json()["summary"]["equation_count"] == 1

    res_search = client.get("/api/v1/ulr/concepts?q=Newton", headers=headers)
    assert res_search.status_code == 200
    body = res_search.json()
    assert body["total_concepts"] == 1
    assert len(body["concepts"]) == 1
    assert body["concepts"][0]["title"] == "Newton's Second Law"


def test_learn_explain_define_quiz_submit_and_revision(monkeypatch) -> None:
    settings = Settings(environment="testing", gemini_api_key="super-secret-gemini-key")
    app = create_app(settings)
    user_id = uuid.uuid4()
    source_id = uuid.uuid4()
    ulr_doc = _sample_ulr(source_id)
    now = datetime.now(timezone.utc)

    stored_artifacts: dict[uuid.UUID, SimpleNamespace] = {
        uuid.uuid4(): SimpleNamespace(
            id=uuid.uuid4(),
            user_id=user_id,
            session_id=None,
            artifact_type="ULRDocument",
            content=ulr_doc.model_dump(mode="json"),
            source_references=[{"source_id": str(source_id), "filename": "motion.pdf"}],
            created_at=now,
        )
    }

    async def fake_create_session(self, *, user_id: uuid.UUID, title: str):
        return SimpleNamespace(id=uuid.uuid4(), user_id=user_id, title=title, created_at=now)

    async def fake_create_artifact(
        self,
        *,
        user_id: uuid.UUID,
        artifact_type: str,
        content: dict,
        source_references=None,
        session_id=None,
        task_id=None,
    ):
        art_id = uuid.uuid4()
        rec = SimpleNamespace(
            id=art_id,
            user_id=user_id,
            session_id=session_id,
            artifact_type=artifact_type,
            content=content,
            source_references=source_references or [],
            created_at=now,
        )
        stored_artifacts[art_id] = rec
        return rec

    async def fake_get_artifact(self, artifact_id: uuid.UUID, *, user_id: uuid.UUID):
        return stored_artifacts[artifact_id]

    async def fake_list_artifacts(self, user_id: uuid.UUID, *, limit: int = 20, offset: int = 0):
        return [a for a in stored_artifacts.values() if a.user_id == user_id]

    monkeypatch.setattr(LearningSessionRepository, "create", fake_create_session)
    monkeypatch.setattr(LearningArtifactRepository, "create", fake_create_artifact)
    monkeypatch.setattr(LearningArtifactRepository, "get_by_id_and_owner", fake_get_artifact)
    monkeypatch.setattr(LearningArtifactRepository, "list_by_owner", fake_list_artifacts)

    async def _fake_session():
        yield SimpleNamespace()

    def _fake_learning_service():
        return LearningAPIService(
            session=SimpleNamespace(),
            settings=settings,
            provider_override=DeterministicFakeProvider(),
        )

    def _fake_analysis_service():
        return DocumentAnalysisService(
            session=SimpleNamespace(),
            settings=settings,
            provider_override=DeterministicFakeProvider(),
        )

    app.dependency_overrides[get_db_session] = _fake_session
    app.dependency_overrides[_get_learning_service] = _fake_learning_service
    app.dependency_overrides[_get_analysis_service] = _fake_analysis_service
    client = TestClient(app)
    headers = _auth_headers(settings, user_id)

    # 1. Explain
    r_exp = client.post(
        "/api/v1/learn/explain",
        headers=headers,
        json={"topic": "Newton's Second Law", "depth": "intermediate"},
    )
    assert r_exp.status_code == 200
    assert r_exp.json()["artifact_type"] == "ExplanationArtifact"

    # 2. Define
    r_def = client.post(
        "/api/v1/learn/define",
        headers=headers,
        json={"term": "Acceleration"},
    )
    assert r_def.status_code == 200
    assert r_def.json()["artifact_type"] == "DefinitionArtifact"

    # 3. Quiz + Submit
    r_quiz = client.post(
        "/api/v1/learn/quiz",
        headers=headers,
        json={"topic": "Newton's Second Law", "count": 2},
    )
    assert r_quiz.status_code == 200
    quiz_art_id = r_quiz.json()["artifact_id"]
    questions = r_quiz.json()["content"]["questions"]
    answers = {q["question_id"]: q["correct_answer"] for q in questions}

    r_sub = client.post(
        f"/api/v1/learn/quiz/{quiz_art_id}/submit",
        headers=headers,
        json={"answers": answers},
    )
    assert r_sub.status_code == 200
    assert r_sub.json()["accuracy_pct"] == 100.0

    # 4. History
    r_hist = client.get("/api/v1/learn/history", headers=headers)
    assert r_hist.status_code == 200
    assert r_hist.json()["practice_attempts"] == 1
    assert r_hist.json()["average_accuracy_pct"] == 100.0

    # 5. Revision plan (auto-pulls concepts from ULR)
    future = (date.today() + timedelta(days=7)).isoformat()
    r_rev = client.post(
        "/api/v1/revision/plan",
        headers=headers,
        json={"exam_date": future, "hours_per_day": 2.0},
    )
    assert r_rev.status_code == 200
    assert len(r_rev.json()["tasks"]) >= 1

    # 6. AI Status never leaks API key
    r_ai = client.get("/api/v1/ai/status")
    assert r_ai.status_code == 200
    assert r_ai.json()["configured"] is True
    assert "super-secret-gemini-key" not in r_ai.text
