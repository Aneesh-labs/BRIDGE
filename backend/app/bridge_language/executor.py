"""Restricted BLOL ExecutionEngine: executes only validated ExecutionPlans."""

from __future__ import annotations

from dataclasses import dataclass

from .errors import BLOLError, ExecutionError, StorageError
from .models import (
    BaseArtifact,
    InteractionEvent,
    LearningTask,
    ModelInvocation,
)
from .planner import ExecutionContext, ExecutionPlan, PermissionChecker
from .providers import AIProvider
from .registry import OperationRegistry
from .storage import StorageBackend


@dataclass(frozen=True)
class ExecutionResult:
    task: LearningTask
    artifacts: tuple[BaseArtifact, ...]
    bindings: dict[str, BaseArtifact]
    events: tuple[InteractionEvent, ...]
    invocations: tuple[ModelInvocation, ...]


class ExecutionEngine:
    """Executes an immutable, validated ExecutionPlan through registered handlers."""

    def __init__(
        self,
        registry: OperationRegistry,
        storage: StorageBackend,
        provider: AIProvider,
    ) -> None:
        self._registry = registry
        self._storage = storage
        self._provider = provider
        self._permission_checker = PermissionChecker(registry)

    def execute(self, plan: ExecutionPlan, context: ExecutionContext) -> ExecutionResult:
        if not isinstance(plan, ExecutionPlan):
            raise ExecutionError(
                "ExecutionEngine accepts only a validated ExecutionPlan; raw ASTs or source strings are rejected.",
                code="BLOL-X010",
            )

        # Enforce permissions, capabilities, and handler readiness before any execution
        self._permission_checker.check(plan, context)

        # Verify session exists, is owned by user, and is active
        session = self._storage.get_session(context.session_id, user_id=context.user_id)
        if session.status != "active":
            raise StorageError(
                f"Cannot execute BLOL plan in closed session {session.session_id!r}.",
                code="BLOL-X006",
            )

        task = self._storage.create_task(
            LearningTask(
                session_id=context.session_id,
                user_id=context.user_id,
                plan_id=plan.plan_id,
                blol_source_hash=plan.source_hash,
                status="running",
            )
        )

        bound_artifacts: dict[str, BaseArtifact] = {}
        artifacts: list[BaseArtifact] = []
        events: list[InteractionEvent] = []
        invocations: list[ModelInvocation] = []

        for step in plan.steps:
            handler = self._registry.get_handler(step.op_name, version=step.op_version)
            started_evt = self._storage.record_event(
                InteractionEvent(
                    user_id=context.user_id,
                    session_id=context.session_id,
                    task_id=task.task_id,
                    event_type="operation_started",
                    operation=step.op_name,
                    source_refs=step.material_refs,
                    input_refs=step.artifact_handle_refs,
                    validation_state="valid",
                    execution_state="started",
                    correlation_id=context.correlation_id,
                )
            )
            events.append(started_evt)

            try:
                artifact, invocation = handler(
                    step,
                    context,
                    task.task_id,
                    bound_artifacts,
                    self._storage,
                    self._provider,
                )
                step_idem_key = (
                    f"{context.idempotency_key}:{step.step_index}"
                    if context.idempotency_key
                    else None
                )
                saved = self._storage.save_artifact(artifact, idempotency_key=step_idem_key)
                invocations.append(invocation)
                artifacts.append(saved)
                if step.binding_name is not None:
                    bound_artifacts[step.binding_name] = saved

                completed_evt = self._storage.record_event(
                    InteractionEvent(
                        user_id=context.user_id,
                        session_id=context.session_id,
                        task_id=task.task_id,
                        event_type="operation_completed",
                        operation=step.op_name,
                        source_refs=step.material_refs,
                        input_refs=step.artifact_handle_refs,
                        output_ref=saved.artifact_id,
                        model_invocation_id=invocation.invocation_id,
                        validation_state="valid",
                        execution_state="succeeded",
                        correlation_id=context.correlation_id,
                    )
                )
                events.append(completed_evt)

            except BLOLError as exc:
                self._storage.record_event(
                    InteractionEvent(
                        user_id=context.user_id,
                        session_id=context.session_id,
                        task_id=task.task_id,
                        event_type="operation_failed",
                        operation=step.op_name,
                        source_refs=step.material_refs,
                        input_refs=step.artifact_handle_refs,
                        validation_state="invalid" if "Validation" in exc.category else "valid",
                        execution_state="failed",
                        correlation_id=context.correlation_id,
                    )
                )
                self._storage.update_task_status(
                    task.task_id, user_id=context.user_id, status="failed"
                )
                raise
            except Exception as exc:
                self._storage.record_event(
                    InteractionEvent(
                        user_id=context.user_id,
                        session_id=context.session_id,
                        task_id=task.task_id,
                        event_type="operation_failed",
                        operation=step.op_name,
                        source_refs=step.material_refs,
                        input_refs=step.artifact_handle_refs,
                        validation_state="valid",
                        execution_state="failed",
                        correlation_id=context.correlation_id,
                    )
                )
                self._storage.update_task_status(
                    task.task_id, user_id=context.user_id, status="failed"
                )
                raise ExecutionError(
                    f"Unexpected runtime failure in {step.op_name}.",
                    code="BLOL-X001",
                    operation=step.op_name,
                ) from exc

        completed_task = self._storage.update_task_status(
            task.task_id, user_id=context.user_id, status="completed"
        )
        return ExecutionResult(
            task=completed_task,
            artifacts=tuple(artifacts),
            bindings=bound_artifacts,
            events=tuple(events),
            invocations=tuple(invocations),
        )
