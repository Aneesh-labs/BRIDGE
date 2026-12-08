# BRIDGE Database Design (Stage 3, Cycle 2)

## Technology Stack
- **Database:** PostgreSQL
- **ORM:** SQLAlchemy 2.x (async engine + `asyncpg`)
- **Migrations:** Alembic (`alembic.ini`, `backend/alembic/`)

## Entities & Relationships
- `users` (1) <-> (0..1) `learner_profiles` (`user_id` unique FK, `ON DELETE CASCADE`)
- `users` (1) -> (N) `learning_sessions` (`ON DELETE CASCADE`)
- `learning_sessions` (1) -> (N) `learning_tasks` (`ON DELETE CASCADE`)
- `learning_sessions` (1) -> (N) `interaction_events` (append-only; `task_id` `ON DELETE SET NULL`)
- `users` (1) -> (N) `source_records` (Layer 1 metadata; unique `(user_id, storage_reference)`)
- `users` (1) -> (N) `learning_artifacts` (Layer 3 artifacts; optional `session_id`/`task_id` `ON DELETE SET NULL`)

## Migration Commands
```powershell
# Generate offline SQL
alembic upgrade head --sql

# Apply migrations to configured DATABASE_URL
alembic upgrade head

# Rollback one revision
alembic downgrade -1
```
