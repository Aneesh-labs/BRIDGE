# BLOL Execution Model

1. **Compiler Isolation:** Lexer, Parser, Semantic Validator, and Type Resolver run purely in-memory with zero I/O, AI, DB, or network access.
2. **Immutable Execution Plan:** `ExecutionPlanner` converts a `TypedProgram` into a frozen `ExecutionPlan` containing ordered `PlannedStep` items, resolved dependencies, required permissions, and required capabilities.
3. **Pre-Execution Gate:** `PermissionChecker` verifies user permissions, capability availability, and handler implementation status before any step executes.
4. **Idempotency & Partial Failure:** Each execution receives an `execution_id` and optional `idempotency_key`. Steps execute in dependency order; if step $k$ fails, steps $k+1\dots n$ do not run, already persisted artifacts from $1\dots k-1$ remain intact with `InteractionEvent` failure records for step $k$.
