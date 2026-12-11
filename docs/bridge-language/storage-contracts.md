# BLOL Storage Contracts (Stage 2)

Stage 2 defines abstract `Protocol` / ABC storage interfaces (`SessionStore`, `TaskStore`, `EventStore`, `ArtifactStore`, `SourceStore`, `AssessmentStore`) with explicit `user_id` ownership checks, idempotency keys, and `StorageError` semantics.
An `InMemoryTestStorage` adapter is provided strictly for isolated Stage 2 testing; production PostgreSQL persistence belongs to Stage 3.

## Stage 3 PostgreSQL Transaction & Idempotency Requirements
1. **Task-Level Atomicity vs. Multi-Step Workflows:** In Stage 2 `InMemoryTestStorage`, a failure on step $k$ leaves artifacts from steps $1 \dots k-1$ persisted while recording `operation_failed` for step $k$ and transitioning the task to `failed`. Stage 3 PostgreSQL integration should preserve per-step `save_artifact` + `record_event` atomicity inside a single DB transaction per step, and support optional saga/compensation or resumable step-level idempotency keys (`{idempotency_key}:{step_index}`).
2. **Row-Level Ownership:** All queries (`get_session`, `get_artifact`, `get_material`, `update_task_status`) must filter or assert `owner_user_id = current_user_id` at the database layer.

