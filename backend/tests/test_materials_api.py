"""Regression tests for material listing, upload validation, and ownership enforcement."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.exceptions import AppException
from app.core.security import create_access_token
from app.db.session import get_db_session
from app.main import create_app
from app.repositories.domain import SourceRecordRepository


def _make_auth_headers(settings: Settings, user_id: uuid.UUID, email: str = "student@bridge.edu") -> dict[str, str]:
    token = create_access_token(
        user_id=user_id,
        email=email,
        secret_key=settings.jwt_secret_key.get_secret_value(),
    )
    return {"Authorization": f"Bearer {token}"}


def test_list_materials_requires_auth() -> None:
    app = create_app(Settings(environment="testing"))
    client = TestClient(app)
    res = client.get("/api/v1/materials")
    assert res.status_code == 401
    assert res.json()["error_code"] == "AUTHENTICATION_REQUIRED"


def test_list_materials_returns_only_owners_records(monkeypatch) -> None:
    settings = Settings(environment="testing")
    app = create_app(settings)
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    now = datetime.now(timezone.utc)

    records = [
        SimpleNamespace(
            id=uuid.uuid4(),
            user_id=user_a,
            original_filename="physics.pdf",
            media_type="application/pdf",
            file_size=2048,
            processing_status="processed",
            created_at=now,
        ),
        SimpleNamespace(
            id=uuid.uuid4(),
            user_id=user_b,
            original_filename="private_other.pdf",
            media_type="application/pdf",
            file_size=1024,
            processing_status="processed",
            created_at=now,
        ),
    ]

    async def fake_list_by_owner(self, *, user_id: uuid.UUID, limit: int = 50, offset: int = 0):
        return [r for r in records if r.user_id == user_id]

    from app.repositories.domain import LearningArtifactRepository

    async def fake_list_artifacts(self, user_id: uuid.UUID, *, limit: int = 20, offset: int = 0):
        return []

    monkeypatch.setattr(SourceRecordRepository, "list_by_owner", fake_list_by_owner)
    monkeypatch.setattr(LearningArtifactRepository, "list_by_owner", fake_list_artifacts)

    async def _fake_session():
        yield SimpleNamespace()

    app.dependency_overrides[get_db_session] = _fake_session
    client = TestClient(app)

    res = client.get("/api/v1/materials", headers=_make_auth_headers(settings, user_a))
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 1
    assert data[0]["original_filename"] == "physics.pdf"
    assert "created_at" in data[0]


def test_get_material_status_enforces_ownership(monkeypatch) -> None:
    settings = Settings(environment="testing")
    app = create_app(settings)
    owner_id = uuid.uuid4()
    other_user_id = uuid.uuid4()
    source_id = uuid.uuid4()

    async def fake_get_by_id_and_owner(self, rec_id: uuid.UUID, *, user_id: uuid.UUID):
        if rec_id == source_id and user_id == owner_id:
            return SimpleNamespace(
                id=source_id,
                user_id=owner_id,
                original_filename="notes.md",
                media_type="text/markdown",
                file_size=512,
                processing_status="processed",
                created_at=datetime.now(timezone.utc),
            )
        raise AppException("Source record not found.", error_code="RESOURCE_NOT_FOUND", status_code=404)

    from app.repositories.domain import LearningArtifactRepository

    async def fake_list_artifacts(self, user_id: uuid.UUID, *, limit: int = 20, offset: int = 0):
        return []

    monkeypatch.setattr(SourceRecordRepository, "get_by_id_and_owner", fake_get_by_id_and_owner)
    monkeypatch.setattr(LearningArtifactRepository, "list_by_owner", fake_list_artifacts)

    async def _fake_session():
        yield SimpleNamespace()

    app.dependency_overrides[get_db_session] = _fake_session
    client = TestClient(app)

    res_other = client.get(
        f"/api/v1/materials/{source_id}",
        headers=_make_auth_headers(settings, other_user_id, email="other@bridge.edu"),
    )
    assert res_other.status_code == 404

    res_owner = client.get(
        f"/api/v1/materials/{source_id}",
        headers=_make_auth_headers(settings, owner_id),
    )
    assert res_owner.status_code == 200
    assert res_owner.json()["original_filename"] == "notes.md"


def test_upload_material_rejects_unauthenticated_and_unsupported_type() -> None:
    settings = Settings(environment="testing")
    app = create_app(settings)

    async def _fake_session():
        yield SimpleNamespace()

    app.dependency_overrides[get_db_session] = _fake_session
    client = TestClient(app)

    res_unauth = client.post(
        "/api/v1/materials/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert res_unauth.status_code == 401

    res_bad_ext = client.post(
        "/api/v1/materials/upload",
        headers=_make_auth_headers(settings, uuid.uuid4()),
        files={"file": ("malware.exe", b"MZ", "application/octet-stream")},
    )
    assert res_bad_ext.status_code == 415
    assert res_bad_ext.json()["error_code"] == "UNSUPPORTED_MEDIA_TYPE"
