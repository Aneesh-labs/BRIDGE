# PROJECT BRIDGE

AI-native adaptive educational environment built on a three-layer architecture (Original Material Layer, Universal Learning Representation, Learning Experience Layer) orchestrated by **BLOL (BRIDGE Learning Operations Language)**.

## Current Development Status
- **Stage 2 (BLOL Foundation):** Implemented and verified (compiler pipeline, type system, operation registry, immutable execution plans, permission/capability checks, `EXPLAIN`/`DEFINE`/`QUIZ` vertical slice with fake deterministic provider, session/task/event models, and in-memory test storage contracts).
- **Next Stage:** Stage 3 — UI-less backend construction (FastAPI, PostgreSQL/Supabase, pgvector, real storage adapters).

## Architecture Overview
```text
BLOL Source -> Lexer -> Parser -> AST -> Semantic Validator -> Type Resolver -> Typed AST
  -> Execution Planner -> Immutable Execution Plan -> Permission & Capability Checks
  -> Execution Engine -> Registered Handlers -> AIProvider / Deterministic Tools
  -> OutputValidator -> StorageBackend
```
Deep specifications live in [docs/architecture-overview.md](docs/architecture-overview.md) and [docs/bridge-language/language-specification-v0.1.md](docs/bridge-language/language-specification-v0.1.md).

## Setup & Verification
```bash
pip install -r requirements.txt
pytest backend/tests/bridge_language --cov=app.bridge_language --cov-report=term-missing -q
python scripts/blol_health_check.py
```

## Implemented vs. Unimplemented Operations
- **Implemented (Vertical Slice):** `EXPLAIN`, `DEFINE`, `QUIZ` (tested against `DeterministicFakeProvider`).
- **Specified (Unimplemented in Stage 2):** `DERIVE`, `SOLVE`, `COMPARE`, `SUMMARISE`, `ASSESS`, `EVALUATE`, `REVISE`, `PLAN`, `VISUALISE`.

## Known Limitations
- Storage uses `InMemoryTestStorage` (test adapter only; no PostgreSQL persistence yet).
- AI execution uses `DeterministicFakeProvider` (no live Gemini API calls in Stage 2).
