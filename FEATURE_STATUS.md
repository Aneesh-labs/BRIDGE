# FEATURE_STATUS.md

## Stage 2 — BLOL (BRIDGE Learning Operations Language)

| Feature / Component | Status | Notes |
|---|---|---|
| BLOL v0.1 Specification & Grammar | COMPLETE | Documented in `docs/bridge-language/` |
| Lexer (`lexer.py`) | COMPLETE | Lark LALR lexer, bounds checks, source spans |
| Parser & Immutable AST (`parser.py`, `ast.py`) | COMPLETE | 12 canonical examples + negative tests pass |
| Semantic Validator & Type Resolver (`validator.py`, `types.py`) | COMPLETE | Strict `Artifact` vs `ArtifactHandle<T>` distinction |
| Operation Registry (`registry.py`) | COMPLETE | 12 ops specified; `EXPLAIN`, `DEFINE`, `QUIZ` implemented |
| Execution Planner & Permission Checker (`planner.py`) | COMPLETE | Frozen `ExecutionPlan`, dependency & capability checks |
| Vertical Slice Handlers (`EXPLAIN`, `DEFINE`, `QUIZ`) | COMPLETE | Tested with `DeterministicFakeProvider` & `OutputValidator` |
| Remaining 9 Ops (`DERIVE`..`VISUALISE`) | NOT STARTED | Specified in registry; cleanly rejected at runtime |
| Session / Task / Event / Storage Contracts | COMPLETE | `InMemoryTestStorage` test adapter only (PostgreSQL is Stage 3) |
| Health Check (`scripts/blol_health_check.py`) | COMPLETE | Executable verification script |

## Stage 3, Cycle 1 — Basic Backend Foundation

| Feature / Component | Status | Notes |
|---|---|---|
| FastAPI App Factory & Lifespan (`main.py`) | COMPLETE | Lightweight startup, CORS, `/api/v1` prefix |
| Configuration (`core/config.py`, `.env.example`) | COMPLETE | Pydantic validation + `.env` & env var loading |
| Structured Logging (`core/logging.py`) | COMPLETE | Environment-aware stdlib logging |
| Centralised Exceptions (`core/exceptions.py`) | COMPLETE | `AppException`, 422, HTTP, 500 masking |
| Request ID Middleware (`middleware/request_id.py`) | COMPLETE | `X-Request-ID` header propagation |
| Liveness Health Endpoint (`GET /api/v1/health`) | COMPLETE | Returns liveness only (no DB/AI claims) |

## Stage 3, Cycle 2 — Database and Storage Infrastructure

| Feature / Component | Status | Notes |
|---|---|---|
| Database Config (`core/config.py`, `.env.example`) | COMPLETE | `DATABASE_URL`, pool settings, production guard |
| SQLAlchemy 2.x Base, Engine & Models (`db/`) | COMPLETE | 7 UUID/UTC models with explicit FKs & indexes |
| Ownership-Aware Repositories (`repositories/domain.py`) | COMPLETE | Scoped by `user_id`; append-only `InteractionEvent` |
| Object Storage Interface (`services/storage_service.py`) | COMPLETE | Abstract `ObjectStorageInterface` (Cycle 3 impl) |
| Alembic Migrations (`alembic.ini`, `backend/alembic/`) | COMPLETE | `0001_initial_schema` upgrade & downgrade |
| Readiness Endpoint (`GET /api/v1/health/ready`) | COMPLETE | Checks live DB reachability |

## Stage 3, Cycle 3 — Material Processing and ULR

| Feature / Component | Status | Notes |
|---|---|---|
| Local Object Storage (`services/local_storage.py`) | COMPLETE | Atomic writes, traversal prevention |
| File Validation (`ingestion/validation.py`) | COMPLETE | Extension, MIME, magic-bytes, SHA-256, size cap |
| Extractors (`ingestion/extractors.py`) | COMPLETE | PDF, DOCX, TXT/MD, Image + OCRAdapter |
| Segmentation (`ingestion/segmentation.py`) | COMPLETE | Deterministic, ordered, provenance-preserving |
| ULR Schema, Builder & Validator (`ulr/`) | COMPLETE | Versioned `1.0.0`, no fabricated confidence |
| Ingestion Service & Fail-Closed Routes | COMPLETE | `401` without auth; orphan cleanup on failure |

## Stage 3, Cycle 4 — Learning Backend & Black-Box Audit

| Feature / Component | Status | Notes |
|---|---|---|
| Context Retrieval (`services/context_retrieval.py`) | COMPLETE | Deterministic lexical retrieval, `user_id` scoped |
| Assessment & Grading (`services/assessment_service.py`) | COMPLETE | Deterministic MCQ/numerical/TF grading |
| Revision Planner (`services/revision_planner.py`) | COMPLETE | Deterministic schedule + validation |
| Learning Orchestrator (`services/learning_orchestrator.py`) | COMPLETE | Connects ULR -> BLOL (`EXPLAIN`/`DEFINE`/`QUIZ`) |
| Stage 3 Final Black-Box Audit (`docs/audits/`) | COMPLETE | `88 passed, 1 skipped` (live PG unverified) |

## Stage 4, Unit 4.1 — Gemini API Access Engineering

| Feature / Component | Status | Notes |
|---|---|---|
| Gemini Config (`GEMINI_API_KEY` `SecretStr`) | COMPLETE | `.env.example` placeholder; never logged |
| Dynamic Model Discovery (`ai/gemini_registry.py`) | COMPLETE | Qualification probes, ranking, circuit breaker, `gemini_only` |
| `GeminiAIProvider` (`ai/gemini_provider.py`) | COMPLETE | Automatic fallback, `HttpOptions` timeout, async `aio`, token tracking |
| Educational Prompt System (`ai/prompts/`) | COMPLETE | `EXPLAIN`/`DEFINE`/`QUIZ` v1.0.0, grounding modes, eval harness |

## Stage 5.1 — Frontend Foundation

| Feature / Component | Status | Notes |
|---|---|---|
| Vue 3 + Vite + TS + Pinia + Router (`frontend/`) | COMPLETE | `typecheck`, `lint`, `vitest`, `vite build` pass |
| Design Tokens (`frontend/src/styles/tokens.css`) | COMPLETE | `#F7F8F7`, `#347D78`, Inter, responsive |
| 8 Routes (`/`, `/login`, `/register`, `/materials`, `/library`, `/practice`, `/revision`, `/settings`) | COMPLETE | Dashboard checks `/api/v1/health`; others are Stage 5.2 placeholders |
| Vercel Frontend Config (`frontend/vercel.json`) | COMPLETE | Set Vercel Root Directory to `frontend` |

## Assessment Intelligence Engine 1.0

| Feature / Component | Status | Notes |
|---|---|---|
| Source Content Classifier & Exclusion Inventory (`assessment/source/`) | COMPLETE | Separates instructional blocks from textbook exercises & answer keys |
| Blueprint Engine, 18 Archetypes & 7 Subject Strategies (`assessment/planning/`, `strategies/`) | COMPLETE | 1.3–1.5x candidate pool, concept quotas, difficulty & Bloom targets |
| Small-Batch Candidate Generator (`assessment/generation/`) | COMPLETE | 4–8 slot batches preserving `CURATE_QUIZ_BATCH` & AI Gateway routing |
| Global Originality Engine (`assessment/originality/`) | COMPLETE | Exact, lexical, structural fingerprint, semantic overlap, exercise check |
| Independent Quality Evaluator (`assessment/evaluation/`) | COMPLETE | 100-pt weighted rubric + hard rejection overrides |
| Academic Answer Verification (`assessment/verification/`) | COMPLETE | SymPy math verification (no `eval`/`exec`), 4-option MCQ, shuffle safety |
| Diversity Selection & Bounded Repair (`assessment/selection/`, `services/assessment_engine.py`) | COMPLETE | Max 2 repairs, honest shortfall reporting, stable `q_id`/`a_id` |
| Bank Versioning & Practice/Materials UI (`assessment/repositories/`, `PracticeView.vue`) | COMPLETE | Non-destructive `bank_version`, difficulty & shortfall metadata |
| Benchmark Harness & Docs (`assessment/metrics/`, `docs/assessment-engine/`) | COMPLETE | 15 docs + deterministic defect/quality benchmark |
