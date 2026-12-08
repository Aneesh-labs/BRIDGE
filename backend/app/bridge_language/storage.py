"""Storage contracts (Stage 2) and isolated InMemoryTestStorage adapter."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from .errors import PermissionDeniedError, StorageError
from .models import (
    VALID_TASK_TRANSITIONS,
    BaseArtifact,
    InteractionEvent,
    LearningSession,
    LearningTask,
)


@dataclass(frozen=True)
class StoredMaterial:
    """Metadata + text excerpts representing a Layer 1 material owned by a user."""

    material_id: str
    owner_user_id: str
    title: str
    total_pages: int
    page_texts: dict[int, str]


class StorageBackend(ABC):
    """Abstract persistence contract for BLOL runtime (implemented in Stage 3 for PostgreSQL)."""

    @abstractmethod
    def create_session(self, session: LearningSession) -> LearningSession: ...

    @abstractmethod
    def get_session(self, session_id: str, *, user_id: str) -> LearningSession: ...

    @abstractmethod
    def close_session(self, session_id: str, *, user_id: str) -> LearningSession: ...

    @abstractmethod
    def create_task(self, task: LearningTask) -> LearningTask: ...

    @abstractmethod
    def update_task_status(
        self, task_id: str, *, user_id: str, status: str
    ) -> LearningTask: ...

    @abstractmethod
    def save_artifact(
        self,
        artifact: BaseArtifact,
        *,
        idempotency_key: str | None = None,
    ) -> BaseArtifact: ...

    @abstractmethod
    def get_artifact(self, artifact_id: str, *, user_id: str) -> BaseArtifact: ...

    @abstractmethod
    def record_event(self, event: InteractionEvent) -> InteractionEvent: ...

    @abstractmethod
    def list_events_for_task(self, task_id: str, *, user_id: str) -> list[InteractionEvent]: ...

    @abstractmethod
    def get_material(self, material_id: str, *, user_id: str) -> StoredMaterial: ...


class InMemoryTestStorage(StorageBackend):
    """In-memory test adapter for isolated Stage 2 tests.

    WARNING: Test adapter only — does NOT provide production persistence.
    """

    def __init__(self, *, fail_on_save: bool = False) -> None:
        self._sessions: dict[str, LearningSession] = {}
        self._tasks: dict[str, LearningTask] = {}
        self._artifacts: dict[str, BaseArtifact] = {}
        self._idempotency_artifacts: dict[str, str] = {}
        self._events: dict[str, InteractionEvent] = {}
        self._materials: dict[str, StoredMaterial] = {}
        self._fail_on_save = fail_on_save

    def add_test_material(self, material: StoredMaterial) -> None:
        self._materials[material.material_id] = material

    def create_session(self, session: LearningSession) -> LearningSession:
        if session.session_id in self._sessions:
            raise StorageError(f"Duplicate session {session.session_id!r}.", code="BLOL-X003")
        self._sessions[session.session_id] = session
        return session

    def get_session(self, session_id: str, *, user_id: str) -> LearningSession:
        sess = self._sessions.get(session_id)
        if sess is None:
            raise StorageError(f"Session {session_id!r} not found.", code="BLOL-X004")
        if sess.user_id != user_id:
            raise PermissionDeniedError(
                f"User {user_id!r} does not own session {session_id!r}.",
                code="BLOL-P002",
            )
        return sess

    def close_session(self, session_id: str, *, user_id: str) -> LearningSession:
        sess = self.get_session(session_id, user_id=user_id)
        if sess.status == "closed":
            raise StorageError(
                f"Session {session_id!r} is already closed.",
                code="BLOL-X005",
            )
        from datetime import datetime, timezone

        closed = sess.model_copy(
            update={"status": "closed", "closed_at": datetime.now(timezone.utc)}
        )
        self._sessions[session_id] = closed
        return closed

    def create_task(self, task: LearningTask) -> LearningTask:
        sess = self.get_session(task.session_id, user_id=task.user_id)
        if sess.status != "active":
            raise StorageError(
                f"Cannot create task in non-active session {sess.session_id!r}.",
                code="BLOL-X006",
            )
        if task.task_id in self._tasks:
            raise StorageError(f"Duplicate task {task.task_id!r}.", code="BLOL-X003")
        self._tasks[task.task_id] = task
        return task

    def update_task_status(
        self, task_id: str, *, user_id: str, status: str
    ) -> LearningTask:
        task = self._tasks.get(task_id)
        if task is None:
            raise StorageError(f"Task {task_id!r} not found.", code="BLOL-X004")
        if task.user_id != user_id:
            raise PermissionDeniedError(
                f"User {user_id!r} does not own task {task_id!r}.",
                code="BLOL-P002",
            )
        allowed = VALID_TASK_TRANSITIONS.get(task.status, frozenset())
        if status not in allowed:
            raise StorageError(
                f"Invalid task state transition from {task.status!r} to {status!r}.",
                code="BLOL-X007",
            )
        updated = task.model_copy(update={"status": status})
        self._tasks[task_id] = updated
        return updated

    def save_artifact(
        self,
        artifact: BaseArtifact,
        *,
        idempotency_key: str | None = None,
    ) -> BaseArtifact:
        if self._fail_on_save:
            raise StorageError("Simulated storage persistence failure.", code="BLOL-X002")
        if idempotency_key is not None and idempotency_key in self._idempotency_artifacts:
            existing_id = self._idempotency_artifacts[idempotency_key]
            return self._artifacts[existing_id]
        if artifact.artifact_id in self._artifacts:
            raise StorageError(
                f"Duplicate artifact ID {artifact.artifact_id!r}.",
                code="BLOL-X003",
            )
        self._artifacts[artifact.artifact_id] = artifact
        if idempotency_key is not None:
            self._idempotency_artifacts[idempotency_key] = artifact.artifact_id
        return artifact

    def get_artifact(self, artifact_id: str, *, user_id: str) -> BaseArtifact:
        art = self._artifacts.get(artifact_id)
        if art is None:
            raise StorageError(f"Artifact {artifact_id!r} not found.", code="BLOL-X004")
        if art.owner_user_id != user_id:
            raise PermissionDeniedError(
                f"User {user_id!r} does not own artifact {artifact_id!r}.",
                code="BLOL-P002",
            )
        return art

    def record_event(self, event: InteractionEvent) -> InteractionEvent:
        if event.event_id in self._events:
            raise StorageError(f"Duplicate event ID {event.event_id!r}.", code="BLOL-X003")
        self._events[event.event_id] = event
        return event

    def list_events_for_task(self, task_id: str, *, user_id: str) -> list[InteractionEvent]:
        return [
            evt
            for evt in self._events.values()
            if evt.task_id == task_id and evt.user_id == user_id
        ]

    def get_material(self, material_id: str, *, user_id: str) -> StoredMaterial:
        mat = self._materials.get(material_id)
        if mat is None:
            raise StorageError(f"Material {material_id!r} not found.", code="BLOL-R001")
        if mat.owner_user_id != user_id:
            raise PermissionDeniedError(
                f"User {user_id!r} does not own material {material_id!r}.",
                code="BLOL-P002",
            )
        return mat
