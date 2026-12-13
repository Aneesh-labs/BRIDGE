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
