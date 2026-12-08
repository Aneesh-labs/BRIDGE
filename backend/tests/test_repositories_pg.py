"""PostgreSQL integration tests for ownership-aware repositories.

Skipped automatically unless TEST_DATABASE_URL is set to a live PostgreSQL instance.
"""

from __future__ import annotations

import os
import pytest

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DB_URL,
    reason="TEST_DATABASE_URL not set; skipping live PostgreSQL integration tests.",
)


@pytest.mark.asyncio
async def test_postgresql_cross_user_isolation_and_rollback() -> None:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    from app.core.exceptions import AppException
    from app.db.base import Base
    from app.repositories.domain import (
        InteractionEventRepository,
        LearningSessionRepository,
        LearningTaskRepository,
        UserRepository,
    )

    assert TEST_DB_URL is not None
    engine = create_async_engine(TEST_DB_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        users = UserRepository(session)
        u1 = await users.create(email="u1@example.com", display_name="User 1")
        u2 = await users.create(email="u2@example.com", display_name="User 2")

        sessions = LearningSessionRepository(session)
        s1 = await sessions.create(user_id=u1.id, title="U1 Session")

        # Cross-user access must fail
        with pytest.raises(AppException) as exc_info:
            await sessions.get_by_id_and_owner(s1.id, user_id=u2.id)
        assert exc_info.value.status_code == 404

        tasks = LearningTaskRepository(session)
        with pytest.raises(AppException):
            await tasks.create(user_id=u2.id, session_id=s1.id, task_type="EXPLAIN")

        t1 = await tasks.create(user_id=u1.id, session_id=s1.id, task_type="EXPLAIN")
        events = InteractionEventRepository(session)
        evt = await events.append(
            user_id=u1.id, session_id=s1.id, task_id=t1.id, event_type="started"
        )
        assert evt.user_id == u1.id
        await session.rollback()

    await engine.dispose()
