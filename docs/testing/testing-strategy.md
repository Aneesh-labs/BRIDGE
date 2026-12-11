# BLOL Testing Strategy

- **Unit & Contract Tests:** Lexer, Parser, AST, Semantic Validator, Type Resolver, Operation Registry, Execution Planner, Permissions, Runtime Handlers, Sessions/Events, Storage Contracts, Error Model, Security Boundaries.
- **Golden Tests:** Canonical valid and invalid `.blol` fixtures verified across lexing, parsing, semantics, typing, and planning.
- **Coverage Target:** >= 90% statement coverage across `backend/app/bridge_language/`.
- **Commands:**
  - `pytest backend/tests/bridge_language -q`
  - `pytest backend/tests/bridge_language --cov=backend.app.bridge_language --cov-report=term-missing`
  - `python scripts/blol_health_check.py`
