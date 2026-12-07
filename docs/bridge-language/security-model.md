# BLOL Security Model

1. **No Arbitrary Code Execution:** No `eval`, `exec`, `import`, shell, filesystem, or raw SQL primitives exist in BLOL.
2. **Input Bounds:** Parser enforces max source size (64 KB), max statement count (50), and max AST nesting depth (16).
3. **Unvalidated ASTs Rejected:** `ExecutionEngine.execute()` accepts only `ExecutionPlan` instances produced by `ExecutionPlanner`.
4. **Ownership & Permissions:** Every resource reference (`material`, `artifact`, `learner`, `session`) is checked against `ExecutionContext.user_id` before execution.
5. **Prompt-Injection Isolation:** Uploaded material text is fenced inside data-only `SourceContext` envelopes and cannot alter BLOL ASTs, plans, or registry entries.
