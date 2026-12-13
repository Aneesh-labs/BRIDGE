"""Tests for PostgreSQL BYTEA SourceFileBlob schema, storage provider, and workflow retrieval."""

from __future__ import annotations

import hashlib
import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import SourceFileBlob, SourceRecord, User


def _make_sync_session_factory(tmp_path: Path) -> tuple[sessionmaker[Session], object]:
    db_path = tmp_path / "blob_test.db"
    engine = create_engine(f"sqlite:///{db_path}", future=True)

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False), engine


def test_source_file_blob_schema_constraints_and_deferred_content(tmp_path: Path) -> None:
    sf, engine = _make_sync_session_factory(tmp_path)
    try:
        payload = b"%PDF-1.4\nhello world binary\x00\xff"
        digest = hashlib.sha256(payload).hexdigest()
        uid = uuid.uuid4()
        sid = uuid.uuid4()

        with sf() as session:
            user = User(id=uid, email="student@example.com", display_name="Student")
            session.add(user)
            session.flush()

            src = SourceRecord(
                id=sid,
                user_id=uid,
                original_filename="notes.pdf",
                media_type="application/pdf",
                file_size=len(payload),
                checksum=digest,
                processing_status="completed",
                storage_reference=f"postgres://sources/{sid}/v1",
                metadata_json={"document_version": 1},
            )
            session.add(src)
            session.flush()

            blob = SourceFileBlob(
                source_id=sid,
                user_id=uid,
                content=payload,
                mime_type="application/pdf",
                size_bytes=len(payload),
                sha256=digest,
                content_version=1,
            )
            session.add(blob)
            session.commit()

        # Verify metadata query does not eagerly load deferred `content`
        with sf() as session:
            res = session.execute(select(SourceFileBlob).where(SourceFileBlob.source_id == sid))
            meta_row = res.scalar_one()
            assert meta_row.sha256 == digest
            assert meta_row.size_bytes == len(payload)
            assert meta_row.content_version == 1
            assert "content" not in meta_row.__dict__
            # Explicit access loads exact bytes
            assert meta_row.content == payload

        # Verify duplicate source_id violates unique constraint
        with sf() as session:
            dup = SourceFileBlob(
                source_id=sid,
                user_id=uid,
                content=b"other",
                mime_type="application/pdf",
                size_bytes=5,
                sha256=hashlib.sha256(b"other").hexdigest(),
                content_version=2,
            )
            session.add(dup)
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

        # Verify deleting SourceRecord cascades to SourceFileBlob
        with sf() as session:
            src_row = session.get(SourceRecord, sid)
            assert src_row is not None
            session.delete(src_row)
            session.commit()

        with sf() as session:
            res = session.execute(select(SourceFileBlob).where(SourceFileBlob.source_id == sid))
            assert res.scalar_one_or_none() is None
    finally:
        engine.dispose()


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set; skipping live PostgreSQL test.")
def test_live_postgres_source_file_blob_roundtrip() -> None:
    import asyncio
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from app.db.session import prepare_asyncpg_url_and_connect_args

    async def _run() -> None:
        url, connect_args = prepare_asyncpg_url_and_connect_args(os.environ["TEST_DATABASE_URL"])
        engine = create_async_engine(url, connect_args=connect_args)
        sf = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with sf() as session:
                res = await session.execute(select(SourceFileBlob).limit(1))
                _ = res.scalar_one_or_none()
        finally:
            await engine.dispose()

    asyncio.run(_run())


class _SyncToAsyncSessionAdapter:
    """Minimal AsyncSession-compatible adapter over a sync SQLAlchemy Session for SQLite unit tests."""

    def __init__(self, sync_session: Session) -> None:
        self._s = sync_session

    def add(self, instance: object) -> None:
        self._s.add(instance)

    async def flush(self) -> None:
        self._s.flush()

    async def commit(self) -> None:
        self._s.commit()

    async def rollback(self) -> None:
        self._s.rollback()

    async def delete(self, instance: object) -> None:
        self._s.delete(instance)

    async def get(self, entity: object, ident: object) -> object | None:
        return self._s.get(entity, ident)

    async def execute(self, statement: object):
        return self._s.execute(statement)

    async def refresh(self, instance: object) -> None:
        self._s.refresh(instance)


def test_postgres_blob_storage_provider_lifecycle_and_factory(tmp_path: Path) -> None:
    import asyncio
    from pydantic import SecretStr
    from app.core.config import Settings
    from app.storage import (
        LocalStorageProvider,
        PostgresBlobStorageProvider,
        StorageError,
        create_storage_provider,
    )

    sf, engine = _make_sync_session_factory(tmp_path)
    try:
        uid = uuid.uuid4()
        other_uid = uuid.uuid4()
        sid = uuid.uuid4()
        payload = b"%PDF-1.5\nSample content for blob provider"
        digest = hashlib.sha256(payload).hexdigest()

        with sf() as sync_sess:
            sync_sess.add(User(id=uid, email="owner@example.com", display_name="Owner"))
            sync_sess.add(User(id=other_uid, email="other@example.com", display_name="Other"))
            sync_sess.flush()
            sync_sess.add(
                SourceRecord(
                    id=sid,
                    user_id=uid,
                    original_filename="lecture.pdf",
                    media_type="application/pdf",
                    file_size=len(payload),
                    checksum=digest,
                    processing_status="completed",
                    storage_reference=f"postgres://sources/{sid}/v1",
                    metadata_json={"document_version": 1},
                )
            )
            sync_sess.commit()

            async_sess = _SyncToAsyncSessionAdapter(sync_sess)  # type: ignore[arg-type]

            async def _run() -> None:
                # Factory checks
                dev_settings = Settings(
                    environment="development",
                    file_storage_backend="local",
                    local_storage_dir=str(tmp_path / "local"),
                )
                assert isinstance(create_storage_provider(dev_settings), LocalStorageProvider)

                prod_local = Settings(
                    environment="production",
                    database_url="postgresql+asyncpg://u:p@localhost/db",
                    jwt_secret_key=SecretStr("prod-secret-long-enough"),
                    file_storage_backend="local",
                )
                with pytest.raises(StorageError) as exc_local:
                    create_storage_provider(prod_local, session=async_sess)  # type: ignore[arg-type]
                assert exc_local.value.error_code == "POSTGRES_STORAGE_REQUIRED"

                prod_pg = Settings(
                    environment="production",
                    database_url="postgresql+asyncpg://u:p@localhost/db",
                    jwt_secret_key=SecretStr("prod-secret-long-enough"),
                    file_storage_backend="postgres",
                )
                with pytest.raises(StorageError) as exc_no_sess:
                    create_storage_provider(prod_pg)
                assert exc_no_sess.value.error_code == "STORAGE_SESSION_REQUIRED"

                provider = create_storage_provider(prod_pg, session=async_sess, user_id=uid)  # type: ignore[arg-type]
                assert isinstance(provider, PostgresBlobStorageProvider)

                ref = await provider.save(
                    source_id=sid,
                    user_id=uid,
                    content=payload,
                    mime_type="application/pdf",
                    content_version=1,
                    sha256=digest,
                )
                await async_sess.commit()
                assert ref.provider == "postgres_bytea"
                assert ref.checksum == digest
                assert ref.size_bytes == len(payload)

                # Metadata & usage
                meta = await provider.get_metadata(source_id=sid, user_id=uid)
                assert meta.size_bytes == len(payload)
                assert meta.checksum == digest
                assert await provider.get_user_usage_bytes(user_id=uid) == len(payload)
                assert await provider.get_user_usage_bytes(user_id=other_uid) == 0

                # Retrieve & checksum verification
                assert await provider.retrieve(source_id=sid, user_id=uid, expected_sha256=digest, expected_version=1) == payload
                assert await provider.verify_checksum(source_id=sid, user_id=uid, expected_sha256=digest) is True

                # Ownership isolation
                with pytest.raises(StorageError) as exc_iso:
                    await provider.retrieve(source_id=sid, user_id=other_uid)
                assert exc_iso.value.status_code == 404

                # Version mismatch
                with pytest.raises(StorageError) as exc_ver:
                    await provider.retrieve(source_id=sid, user_id=uid, expected_version=2)
                assert exc_ver.value.error_code == "CONTENT_VERSION_MISMATCH"

                # Checksum mismatch
                with pytest.raises(StorageError) as exc_sha:
                    await provider.retrieve(source_id=sid, user_id=uid, expected_sha256="0" * 64)
                assert exc_sha.value.error_code == "CHECKSUM_MISMATCH"

                # Delete
                await provider.delete(source_id=sid, user_id=uid)
                await async_sess.commit()
                assert await provider.get_user_usage_bytes(user_id=uid) == 0

            asyncio.run(_run())
    finally:
        engine.dispose()


def test_ingestion_service_postgres_quota_and_streaming_limit(tmp_path: Path) -> None:
    import asyncio
    from io import BytesIO
    from fastapi import UploadFile
    from app.core.exceptions import AppException
    from app.ingestion.service import MaterialIngestionService
    from app.ingestion.validation import read_upload_with_limit, validate_upload
    from app.storage import PostgresBlobStorageProvider

    sf, engine = _make_sync_session_factory(tmp_path)
    try:
        uid = uuid.uuid4()
        with sf() as sync_sess:
            sync_sess.add(User(id=uid, email="quota@example.com", display_name="Quota"))
            sync_sess.commit()

            async_sess = _SyncToAsyncSessionAdapter(sync_sess)  # type: ignore[arg-type]

            async def _run() -> None:
                # 1. WEBP signature validation
                webp_bytes = b"RIFF\x24\x00\x00\x00WEBPVP8 \x18\x00\x00\x00"
                v_webp = validate_upload(
                    filename="diagram.webp",
                    content_type="image/webp",
                    data=webp_bytes,
                    user_id=uid,
                )
                assert v_webp.extension == ".webp"

                with pytest.raises(AppException) as bad_webp:
                    validate_upload(
                        filename="bad.webp",
                        content_type="image/webp",
                        data=b"NOTWEBP",
                        user_id=uid,
                    )
                assert bad_webp.value.error_code == "INVALID_FILE_SIGNATURE"

                # 2. Streaming read limit (413)
                big_file = UploadFile(filename="big.txt", file=BytesIO(b"A" * 500))
                with pytest.raises(AppException) as exc_big:
                    await read_upload_with_limit(big_file, max_bytes=100, chunk_size=32)
                assert exc_big.value.status_code == 413
                assert exc_big.value.error_code == "FILE_TOO_LARGE"

                # 3. MaterialIngestionService + PostgresBlobStorageProvider + quota
                provider = PostgresBlobStorageProvider(async_sess, user_id=uid)  # type: ignore[arg-type]
                svc = MaterialIngestionService(
                    session=async_sess,  # type: ignore[arg-type]
                    storage=provider,
                    max_upload_bytes=200,
                    max_user_storage_bytes=120,
                )
                txt1 = b"Kinematics notes: v = u + at.\nAcceleration is constant."
                outcome = await svc.ingest(
                    user_id=uid,
                    filename="kinematics.txt",
                    content_type="text/plain",
                    data=txt1,
                )
                await async_sess.commit()
                assert outcome.source_record.storage_reference.startswith("postgres://sources/")

                # Retrieve exact bytes from PostgreSQL
                got = await provider.retrieve(
                    source_id=outcome.source_record.id,
                    user_id=uid,
                    expected_sha256=outcome.source_record.checksum,
                )
                assert got == txt1

                # Exceeding user quota (120 bytes) raises 413 STORAGE_QUOTA_EXCEEDED
                txt2 = b"B" * 100
                with pytest.raises(AppException) as exc_quota:
                    await svc.ingest(
                        user_id=uid,
                        filename="second.txt",
                        content_type="text/plain",
                        data=txt2,
                    )
                assert exc_quota.value.status_code == 413
                assert exc_quota.value.error_code == "STORAGE_QUOTA_EXCEEDED"

            asyncio.run(_run())
    finally:
        engine.dispose()


def test_workflow_map_reduce_postgres_blob_verification_and_replay(tmp_path: Path) -> None:
    import asyncio
    from contextlib import asynccontextmanager
    from app.core.config import Settings
    from app.db.models import AnalysisJob, SourceFileBlob
    from app.services.map_reduce_analysis import MapReduceJobRunner
    from app.ingestion.service import MaterialIngestionService
    from app.storage import PostgresBlobStorageProvider
    from app.bridge_language.providers import AIProvider

    class _FakeProvider(AIProvider):
        provider_name = "fake"

        def generate_structured(self, *, operation, task_input, required_capabilities):
            if operation == "CURATE_KNOWLEDGE":
                return ({"formulas": [], "definitions": [], "concepts": []}, "fake-model")
            if operation == "CURATE_SUMMARY":
                return ({"title": "T", "central_idea": "C", "key_takeaways": ["k"], "sections": []}, "fake-model")
            if operation == "CURATE_QUIZ_BATCH":
                return ({"questions": []}, "fake-model")
            return ({}, "fake-model")

    sf, engine = _make_sync_session_factory(tmp_path)
    try:
        uid = uuid.uuid4()
        with sf() as sync_sess:
            sync_sess.add(User(id=uid, email="wf@example.com", display_name="WF"))
            sync_sess.commit()

            @asynccontextmanager
            async def _fake_session_factory():
                yield _SyncToAsyncSessionAdapter(sync_sess)

            async def _run() -> None:
                async_sess = _SyncToAsyncSessionAdapter(sync_sess)
                provider = PostgresBlobStorageProvider(async_sess, user_id=uid)  # type: ignore[arg-type]
                svc = MaterialIngestionService(session=async_sess, storage=provider)  # type: ignore[arg-type]
                outcome = await svc.ingest(
                    user_id=uid,
                    filename="waves.txt",
                    content_type="text/plain",
                    data=b"Wave speed equals frequency times wavelength.",
                )
                job_ok = AnalysisJob(
                    user_id=uid,
                    source_id=outcome.source_record.id,
                    operation_type="FULL_ANALYSIS",
                    idempotency_key="k1",
                    source_content_hash=outcome.source_record.checksum,
                    workflow_version="3.0.0",
                    prompt_version="2.0.0",
                    schema_version="1.0.0",
                    status="QUEUED",
                    current_stage="queued",
                )
                sync_sess.add(job_ok)
                sync_sess.commit()

                settings = Settings(environment="development", file_storage_backend="postgres")
                runner = MapReduceJobRunner(
                    session_factory=_fake_session_factory,  # type: ignore[arg-type]
                    settings=settings,
                    provider_override=_FakeProvider(),
                )
                await runner.run_job(job_id=job_ok.id, user_id=uid)
                refreshed = sync_sess.get(AnalysisJob, job_ok.id)
                assert refreshed is not None
                assert refreshed.status == "COMPLETED"

                # Corrupt checksum -> must fail safely with CHECKSUM_MISMATCH
                blob_row = sync_sess.execute(
                    select(SourceFileBlob).where(SourceFileBlob.source_id == outcome.source_record.id)
                ).scalar_one()
                blob_row.sha256 = "0" * 64
                job_bad = AnalysisJob(
                    user_id=uid,
                    source_id=outcome.source_record.id,
                    operation_type="FULL_ANALYSIS",
                    idempotency_key="k2",
                    source_content_hash=outcome.source_record.checksum,
                    workflow_version="3.0.0",
                    prompt_version="2.0.0",
                    schema_version="1.0.0",
                    status="QUEUED",
                    current_stage="queued",
                )
                sync_sess.add(job_bad)
                sync_sess.commit()
                await runner.run_job(job_id=job_bad.id, user_id=uid)
                refreshed_bad = sync_sess.get(AnalysisJob, job_bad.id)
                assert refreshed_bad is not None
                assert refreshed_bad.status == "FAILED"
                assert refreshed_bad.error_category == "CHECKSUM_MISMATCH"

                # Missing blob -> must fail safely with STORAGE_OBJECT_NOT_FOUND
                sync_sess.delete(blob_row)
                job_missing = AnalysisJob(
                    user_id=uid,
                    source_id=outcome.source_record.id,
                    operation_type="FULL_ANALYSIS",
                    idempotency_key="k3",
                    source_content_hash=outcome.source_record.checksum,
                    workflow_version="3.0.0",
                    prompt_version="2.0.0",
                    schema_version="1.0.0",
                    status="QUEUED",
                    current_stage="queued",
                )
                sync_sess.add(job_missing)
                sync_sess.commit()
                await runner.run_job(job_id=job_missing.id, user_id=uid)
                refreshed_missing = sync_sess.get(AnalysisJob, job_missing.id)
                assert refreshed_missing is not None
                assert refreshed_missing.status == "FAILED"
                assert refreshed_missing.error_category == "STORAGE_OBJECT_NOT_FOUND"

            asyncio.run(_run())
    finally:
        engine.dispose()

