# BLOL Architecture Decisions

- **ADR-001 (2026-12-07): Operation-Block Syntax (`OP arg { key: value }`)** — Selected over SQL-style keyword clauses so new operations and parameters do not require grammar changes.
- **ADR-002 (2026-12-07): Lark Parser** — Selected per Master Blueprint; isolated from execution/I/O.
- **ADR-003 (2026-12-07): Immutable `let` Bindings Only in v0.1** — Excluded loops/conditionals/functions to guarantee termination and static analysis.
- **ADR-004 (2026-12-07): Direct Typed AST to `ExecutionPlan` (No IR in v0.1)** — Deferred IR until v0.2 optimization needs justify it.
- **ADR-005 (2026-12-07): Strict `Artifact` vs. `ArtifactHandle<T>` Separation** — Concrete artifacts and external persistence handles are distinct types.
- **ADR-006 (2026-12-07): `ASSESS` vs. `EVALUATE` Separation** — `ASSESS` constructs/administers assessments; `EVALUATE` grades learner submissions.
