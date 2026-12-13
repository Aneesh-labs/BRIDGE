"""Ownership-aware repositories for BRIDGE domain entities."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.exceptions import AppException
from ..db.models import (
    InteractionEvent,
    LearnerProfile,
    LearningArtifact,
    LearningSession,
    LearningTask,
    SourceRecord,
    User,
)


def _not_found(entity: str) -> AppException:
    return AppException(
        f"{entity} not found.",
        error_code="RESOURCE_NOT_FOUND",
        status_code=404,
    )


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self, *, email: str, display_name: str, password_hash: str | None = None
    ) -> User:
        user = User(
            email=email.strip().lower(),
            display_name=display_name.strip(),
            password_hash=password_hash,
        )
        self._session.add(user)
        await self._session.flush()
        return user

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return await self._session.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.strip().lower())
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()

    async def update_display_name(self, user_id: uuid.UUID, display_name: str) -> User:
        user = await self.get_by_id(user_id)
        if user is None:
            raise _not_found("User")
        user.display_name = display_name.strip()
        await self._session.flush()
        return user


class LearnerProfileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        educational_level: str | None = None,
        preferred_language: str = "en",
        timezone_name: str = "UTC",
        learning_preferences: dict[str, Any] | None = None,
    ) -> LearnerProfile:
        profile = LearnerProfile(
            user_id=user_id,
            educational_level=educational_level,
            preferred_language=preferred_language,
            timezone=timezone_name,
            learning_preferences=learning_preferences or {},
        )
        self._session.add(profile)
        await self._session.flush()
        return profile

    async def get_by_user_id(self, user_id: uuid.UUID) -> LearnerProfile | None:
        stmt = select(LearnerProfile).where(LearnerProfile.user_id == user_id)
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()

    async def update(
        self,
        user_id: uuid.UUID,
        *,
        educational_level: str | None = None,
        preferred_language: str | None = None,
        timezone_name: str | None = None,
    ) -> LearnerProfile:
        profile = await self.get_by_user_id(user_id)
        if profile is None:
            raise _not_found("LearnerProfile")
        if educational_level is not None:
            profile.educational_level = educational_level
        if preferred_language is not None:
            profile.preferred_language = preferred_language
        if timezone_name is not None:
            profile.timezone = timezone_name
        await self._session.flush()
        return profile


class LearningSessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        title: str = "Untitled Session",
        metadata: dict[str, Any] | None = None,
    ) -> LearningSession:
        ls = LearningSession(
            user_id=user_id,
            title=title,
            metadata_json=metadata or {},
        )
        self._session.add(ls)
        await self._session.flush()
        return ls

    async def get_by_id_and_owner(
        self, session_id: uuid.UUID, *, user_id: uuid.UUID
    ) -> LearningSession:
        stmt = select(LearningSession).where(
            LearningSession.id == session_id,
            LearningSession.user_id == user_id,
        )
        res = await self._session.execute(stmt)
        ls = res.scalar_one_or_none()
        if ls is None:
            raise _not_found("LearningSession")
        return ls

    async def list_by_owner(
        self, user_id: uuid.UUID, *, limit: int = 20, offset: int = 0
    ) -> list[LearningSession]:
        stmt = (
            select(LearningSession)
            .where(LearningSession.user_id == user_id)
            .order_by(LearningSession.started_at.desc())
            .limit(limit)
            .offset(offset)
        )
        res = await self._session.execute(stmt)
        return list(res.scalars().all())

    async def close_session(
        self, session_id: uuid.UUID, *, user_id: uuid.UUID
    ) -> LearningSession:
        ls = await self.get_by_id_and_owner(session_id, user_id=user_id)
        ls.status = "closed"
        ls.ended_at = datetime.now(timezone.utc)
        await self._session.flush()
        return ls

    async def delete_by_owner(self, session_id: uuid.UUID, *, user_id: uuid.UUID) -> None:
        ls = await self.get_by_id_and_owner(session_id, user_id=user_id)
        await self._session.delete(ls)
        await self._session.flush()


class LearningTaskRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._sessions = LearningSessionRepository(session)

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        task_type: str,
        input_metadata: dict[str, Any] | None = None,
    ) -> LearningTask:
        # Enforce cross-user ownership consistency on parent session
        await self._sessions.get_by_id_and_owner(session_id, user_id=user_id)
        task = LearningTask(
            user_id=user_id,
            session_id=session_id,
            task_type=task_type,
            input_metadata=input_metadata or {},
        )
        self._session.add(task)
        await self._session.flush()
        return task

    async def get_by_id_and_owner(
        self, task_id: uuid.UUID, *, user_id: uuid.UUID
    ) -> LearningTask:
        stmt = select(LearningTask).where(
            LearningTask.id == task_id,
            LearningTask.user_id == user_id,
        )
        res = await self._session.execute(stmt)
        task = res.scalar_one_or_none()
        if task is None:
            raise _not_found("LearningTask")
        return task

    async def list_by_session_and_owner(
        self, session_id: uuid.UUID, *, user_id: uuid.UUID, limit: int = 50, offset: int = 0
    ) -> list[LearningTask]:
        stmt = (
            select(LearningTask)
            .where(LearningTask.session_id == session_id, LearningTask.user_id == user_id)
            .order_by(LearningTask.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        res = await self._session.execute(stmt)
        return list(res.scalars().all())

    async def update_status(
        self, task_id: uuid.UUID, *, user_id: uuid.UUID, status: str
    ) -> LearningTask:
        task = await self.get_by_id_and_owner(task_id, user_id=user_id)
        task.task_status = status
        await self._session.flush()
        return task


class InteractionEventRepository:
    """Append-only repository for interaction events."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._sessions = LearningSessionRepository(session)
        self._tasks = LearningTaskRepository(session)

    async def append(
        self,
        *,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        event_type: str,
        payload: dict[str, Any] | None = None,
        task_id: uuid.UUID | None = None,
    ) -> InteractionEvent:
        await self._sessions.get_by_id_and_owner(session_id, user_id=user_id)
        if task_id is not None:
            await self._tasks.get_by_id_and_owner(task_id, user_id=user_id)
        evt = InteractionEvent(
            user_id=user_id,
            session_id=session_id,
            task_id=task_id,
            event_type=event_type,
            payload=payload or {},
        )
        self._session.add(evt)
        await self._session.flush()
        return evt

    async def list_by_session_and_owner(
        self, session_id: uuid.UUID, *, user_id: uuid.UUID, limit: int = 100, offset: int = 0
    ) -> list[InteractionEvent]:
        stmt = (
            select(InteractionEvent)
            .where(
                InteractionEvent.session_id == session_id,
                InteractionEvent.user_id == user_id,
            )
            .order_by(InteractionEvent.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        res = await self._session.execute(stmt)
        return list(res.scalars().all())


class SourceRecordRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        original_filename: str,
        media_type: str,
        file_size: int,
        checksum: str,
        storage_reference: str,
        metadata: dict[str, Any] | None = None,
        source_id: uuid.UUID | None = None,
    ) -> SourceRecord:
        rec = SourceRecord(
            id=source_id or uuid.uuid4(),
            user_id=user_id,
            original_filename=original_filename,
            media_type=media_type,
            file_size=file_size,
            checksum=checksum,
            storage_reference=storage_reference,
            metadata_json=metadata or {},
        )
        self._session.add(rec)
        await self._session.flush()
        return rec

    async def get_user_storage_usage_bytes(self, user_id: uuid.UUID) -> int:
        from sqlalchemy import func

        stmt = select(func.coalesce(func.sum(SourceRecord.file_size), 0)).where(
            SourceRecord.user_id == user_id
        )
        res = await self._session.execute(stmt)
        return int(res.scalar_one() or 0)

    async def get_by_id_and_owner(
        self, source_id: uuid.UUID, *, user_id: uuid.UUID
    ) -> SourceRecord:
        stmt = select(SourceRecord).where(
            SourceRecord.id == source_id,
            SourceRecord.user_id == user_id,
        )
        res = await self._session.execute(stmt)
        rec = res.scalar_one_or_none()
        if rec is None:
            raise _not_found("SourceRecord")
        return rec

    async def list_by_owner(
        self, user_id: uuid.UUID, *, limit: int = 20, offset: int = 0
    ) -> list[SourceRecord]:
        stmt = (
            select(SourceRecord)
            .where(SourceRecord.user_id == user_id)
            .order_by(SourceRecord.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        res = await self._session.execute(stmt)
        return list(res.scalars().all())

    async def delete_by_owner(self, source_id: uuid.UUID, *, user_id: uuid.UUID) -> None:
        rec = await self.get_by_id_and_owner(source_id, user_id=user_id)
        await self._session.delete(rec)
        await self._session.flush()


class LearningArtifactRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._sessions = LearningSessionRepository(session)
        self._tasks = LearningTaskRepository(session)

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        artifact_type: str,
        content: dict[str, Any],
        source_references: list[dict[str, Any]] | None = None,
        session_id: uuid.UUID | None = None,
        task_id: uuid.UUID | None = None,
    ) -> LearningArtifact:
        if session_id is not None:
            await self._sessions.get_by_id_and_owner(session_id, user_id=user_id)
        if task_id is not None:
            await self._tasks.get_by_id_and_owner(task_id, user_id=user_id)
        art = LearningArtifact(
            user_id=user_id,
            session_id=session_id,
            task_id=task_id,
            artifact_type=artifact_type,
            content=content,
            source_references=source_references or [],
        )
        self._session.add(art)
        await self._session.flush()
        return art

    async def get_by_id_and_owner(
        self, artifact_id: uuid.UUID, *, user_id: uuid.UUID
    ) -> LearningArtifact:
        stmt = select(LearningArtifact).where(
            LearningArtifact.id == artifact_id,
            LearningArtifact.user_id == user_id,
        )
        res = await self._session.execute(stmt)
        art = res.scalar_one_or_none()
        if art is None:
            raise _not_found("LearningArtifact")
        return art

    async def list_by_owner(
        self, user_id: uuid.UUID, *, limit: int = 20, offset: int = 0
    ) -> list[LearningArtifact]:
        stmt = (
            select(LearningArtifact)
            .where(LearningArtifact.user_id == user_id)
            .order_by(LearningArtifact.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        res = await self._session.execute(stmt)
        return list(res.scalars().all())

    async def delete_by_owner(self, artifact_id: uuid.UUID, *, user_id: uuid.UUID) -> None:
        art = await self.get_by_id_and_owner(artifact_id, user_id=user_id)
        await self._session.delete(art)
        await self._session.flush()
