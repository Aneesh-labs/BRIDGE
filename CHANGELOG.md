# CHANGELOG.md

## [Stage 2] - 2026-12-07
### Added
- Formal BLOL v0.1 specification, grammar reference, type system, registry, execution, security, session/event, and storage docs under `docs/`.
- `backend/app/bridge_language/`: `errors.py`, `types.py`, `ast.py`, `lexer.py`, `parser.py`, `registry.py`, `validator.py`, `planner.py`, `models.py`, `providers.py`, `storage.py`, `handlers.py`, `executor.py`.
- `backend/tests/bridge_language/` test suite (50 tests, 94% statement coverage).
- Forensic audit remediations (`BUG-003` task lifecycle state machine, `BUG-004` `RefExpr` option/target validation, `BUG-005` runtime `ArtifactHandle` type enforcement) and `[project]` metadata in `pyproject.toml`.
- `scripts/blol_health_check.py` executable verification script.
