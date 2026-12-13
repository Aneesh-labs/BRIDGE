# CHANGELOG.md

## [Assessment Intelligence Engine 1.0] - 2026-12-13
### Added
- **Multi-Stage Assessment Pipeline (`backend/app/assessment/` & `backend/app/services/assessment_engine.py`):**
  - Source content classifier (`THEORY`..`ANSWER_KEY`) and `ExerciseExclusionInventory` filtering textbook/backside exercises out of generation context.
  - `build_assessment_blueprint()` with `1.3–1.5x` candidate pool, concept quotas, difficulty calibration (`medium`/`hard`/`very_challenging`), 7 subject strategies, and 18 `QuestionArchetype` patterns.
  - Small-batch `CandidateGenerator` (4–8 slots per batch) preserving `CURATE_QUIZ_BATCH` and AI Gateway routing.
  - Global `OriginalityEngine` (exact, lexical, structural fingerprint, targeted semantic overlap, and excluded-exercise matching) catching Case A (`Q3`/`Q18`) and Case B (`Q13`/`Q14`).
  - Independent `QualityExaminer` (100-point weighted rubric + hard rejection overrides) and `AnswerVerifier` with SymPy deterministic math checking (catching Case C `sqrt(16)=16`), 4-option uniqueness, and answer-preserving option shuffling.
  - `BoundedRepairService` (max 2 attempts), `select_diverse_final_bank()` with honest shortfall reporting and stable post-acceptance `q_id`/`a_id`, and `QuestionBankRepository` non-destructive versioning.
  - `evaluate_bank_quality()` benchmark harness and `docs/assessment-engine/00..15*.md`.
- **Pipeline & UI Integration:** Wired `AssessmentEngineService` into `DocumentAnalysisService.analyze_material_full()` and `MapReduceJobRunner.run_job()`, exposed `bank_version`, `engine_version`, `difficulty_distribution`, `insufficient_valid_count`, and `shortfall_reason` in `MaterialStatusResponse`, and updated `MaterialsView.vue` / `PracticeView.vue`.

## [BRIDGE 3.0 - PostgreSQL File Storage] - 2026-12-13
### Added
- **PostgreSQL BYTEA Blob Storage (`0005_add_source_file_blobs`):** Added `SourceFileBlob` ORM model (`content BYTEA` with `deferred=True`, unique `source_id`, `ON DELETE CASCADE`), `PostgresBlobStorageProvider`, `BRIDGE_FILE_STORAGE_BACKEND=postgres` (fail-closed in production), streaming upload size enforcement (`BRIDGE_MAX_UPLOAD_BYTES`, HTTP `413`), per-user storage quotas (`BRIDGE_MAX_USER_STORAGE_BYTES`), `GET /api/v1/materials/storage-usage`, and `scripts/migrate_local_files_to_postgres.py`.
- **Workflow & Health Integration:** `MapReduceJobRunner` verifies `source_file_blobs` SHA-256 and `content_version` from PostgreSQL without touching any local filesystem; `/api/v1/health/ready` reports `file_storage`, `analysis_jobs`, and `ai_gateway` status.
- **Frontend Error Mapping:** Added friendly messages for `FILE_TOO_LARGE`, `STORAGE_QUOTA_EXCEEDED`, `UNSUPPORTED_MEDIA_TYPE`, `INVALID_FILE_SIGNATURE`, `CHECKSUM_MISMATCH`, and `.webp` upload support.

### Removed
- Removed `backend/app/storage/s3.py`, `boto3` from `requirements.txt`, and `STORAGE_BACKEND=s3` / `S3_*` configuration.

## [BRIDGE 3.0 - Production Architecture Evolution] - 2026-12-13
### Added
- **Persistent Object Storage (`146e51f`):** `backend/app/storage/` (`LocalStorageProvider`, `S3ObjectStorageProvider` via `boto3`, tenant-isolated object keys, production guard refusing ephemeral disk) + `GET /api/v1/materials/{source_id}/download` + dry-run-safe `scripts/migrate_local_storage_to_s3.py`.
- **Durable Background Workflows & Map-Reduce (`d47b9e6`):** `analysis_jobs` & `analysis_job_steps` (`0004_add_analysis_jobs`), `AnalysisJobRepository` state machine, `WorkflowDispatcher` (`inline_async` + `render_workflows`), `render_app.py`, `MapReduceJobRunner` (zero section truncation, paragraph splitting, step checkpointing, partial completion), and `/api/v1/learn/analysis-jobs*` endpoints.
- **Unified AI Gateway, ULR Validation, Hybrid Retrieval & Evals (`d5e1c56`):** Unified `resolve_ai_provider()` through `GatewayAIProviderAdapter`, `knowledge_validator.py`, Hybrid RRF retrieval (`ContextRetrievalService(hybrid_enabled=...)`), BLOL-Gateway test, and gold-standard `run_knowledge_extraction_benchmark()`.
- **Frontend Async Job Progress:** Updated `MaterialsView.vue` & `api.ts` for `/learn/analysis-jobs` submission, adaptive polling, reload recovery, and partial/failed job retry.

### Fixed
- **Analyse Notes 502 / 429 Burst Resilience:** Staged `analyze_material_full()` into 2×2 concurrent calls (`Summary + Knowledge`, then `2×25` MCQ batches) with partial-cache reuse, added exponential backoff + jitter for `429 RATE_LIMIT` and LaTeX JSON backslash repair (`_safe_json_loads`) in `GeminiAIProvider`, and mapped rate-limit errors to HTTP `429` (`AI_RATE_LIMITED`).

## [AI Provider & Model Hub v2.0] - 2026-12-12
### Added
- **Domain & Task Registry (`b7a3bd7`):** Provider-independent `NormalizedModel`, tri-state `ModelCapabilities`, `PricingInfo`, `NormalizedAIRequest`/`Response`, `StreamEvent`, `AIHubError` taxonomy, and `DEFAULT_TASK_REGISTRY` (10 tasks).
- **Model Catalogue & Provider Adapters (`f55ee0d`):** `ModelCatalogueService` with strict `VERIFIED_ZERO_TOKEN_PRICING` classification and stale-cache preservation, plus `GeminiAdapter`, `AnthropicAdapter`, and `OpenRouterAdapter`.
- **Envelope Encryption (`95f8679`):** `EnvelopeEncryptionService` (AES-256-GCM with per-credential random 256-bit DEK, AAD binding, key versioning/rotation) and `BRIDGE_BYOK_ENABLED` / `BRIDGE_AI_ENCRYPTION_MASTER_KEY` config.
- **DB, Routing, Gateway & API (`04bd566`):** Alembic `0003_add_ai_provider_hub`, `AIHubRepository`, `CompatibilityEngine`, `RoutingEngine`, BYOK-only fallback, `AIGatewayService` with circuit breaker & usage tracking, and `/api/v1/ai/*` routes.
- **Settings -> AI & Models UI & Service Migration (`c903f13`):** 6-tab `AIModelHubSection.vue` (Overview, Connections, Model Explorer, Task Models, Routing Preferences, Usage & Costs), `useAIHubStore`, and `GatewayAIProviderAdapter` wired into `LearningAPIService` and `DocumentAnalysisService`.

## [Stage 5.5 - 3-Role Analyse Notes, Zero-Error KaTeX & Multi-PDF Practice] - 2026-12-12
### Added
- **Backend 3-Role Analyse Notes (`0915913`):** Added `CURATE_QUIZ_BATCH`, `CURATE_SUMMARY`, and `CURATE_KNOWLEDGE` prompt templates (`backend/app/ai/prompts/templates.py`), `max_output_tokens=8192` default (`backend/app/ai/gemini_provider.py`), and `analyze_material_full()` (`backend/app/services/document_analysis_service.py`) running Summary, Knowledge/Formulas, and two parallel 25-MCQ batches concurrently via `asyncio.gather` and persisting `MaterialSummary`, `MaterialKnowledge`, and `MaterialQuizBank` (50 MCQs) in PostgreSQL.
- **Multi-PDF Practice & Curated Library API (`0915913`):** Added `POST /api/v1/learn/practice/session` (`create_practice_session()` drawing 10/20/30/50 questions from 1–3 analyzed PDFs), updated `GET /api/v1/ulr/concepts` to serve Gemini-curated formulas/definitions/concepts, and added `analyzed`, `question_bank_count`, `formula_count`, and `concept_count` to `MaterialStatusResponse`.
- **Frontend Zero-Error Math & Multi-PDF Practice:** Added `sanitizeLatex()` in `KatexFormula.vue` (`throwOnError: false`), created `RichMathText.vue` for mixed prose + inline/display LaTeX, updated `MaterialsView.vue` (status badges + Analyse Notes refresh), `LibraryView.vue` (All/Formulas/Definitions/Summaries tabs), `ExploreView.vue` (curated concepts + prerequisites + interactive Kinematics plotter), `PracticeView.vue` (1–3 analyzed PDF selector + 10/20/30/50 count), and `AppShell.vue` (`Recent Sections` label for `/revision`).

## [Stage 5.3 - Immersive Learning Experience] - 2026-12-12
### Added
- Dual-theme Light & Dark learning design system (`frontend/src/styles/tokens.css`, `global.css`) with activity-specific accents (teal Library, violet Exploration, amber Practice, cyan Revision) and `prefers-reduced-motion` support.
- `App.vue` smooth page transitions (`page-fade`) and `AppShell.vue` theme switcher + purpose-designed mobile bottom navigation bar (`<=960px`, safe-area padding, `>=44px` touch targets).
- `MaterialsView.vue` search/status filters and live AI Notes Intelligence modal (`POST /api/v1/learn/analyze-notes`).
- `LibraryView.vue` filter tabs + `"Explain deeper"` / `"Practise"` contextual actions; `ExploreView.vue` interactive Kinematics SVG position plotter ($x(t) = v_0 t + \frac{1}{2}at^2$) with live sliders; `PracticeView.vue` `?topic=` query support.

## [Stage 5.4 - Performance & Document Intelligence Overhaul] - 2026-12-12
### Added
- `PerformanceTrace` (`backend/app/core/perf.py`) and shared `get_shared_gemini_registry()` TTL cache (`backend/app/ai/gemini_registry.py`).
- `HierarchicalDocument` & `SectionNode` (`backend/app/ingestion/doc_intelligence.py`) with multi-line PDF heading detection, equation/definition preservation, and `(source_id, content_hash)` caching.
- `DocumentAnalysisService` (`backend/app/services/document_analysis_service.py`) with `POST /api/v1/learn/analyze-notes`, parallel `POST /api/v1/learn/analyze-sections` (`asyncio.gather` + `Semaphore(4)`), and single-call grounded `POST /api/v1/learn/quiz` with duplicate filtering.
- Reproducible benchmark & quality evaluation suite (`backend/tests/test_quality_and_benchmark.py`, `docs/audits/stage5_3_ai_performance_benchmark.md`).

### Fixed
- Set `ThinkingConfig(thinking_budget=0)` and `max_output_tokens=4096` + markdown fence stripping in `GeminiAIProvider` so thinking models do not exhaust output tokens on internal thoughts.

## [Stage 5.4] - 2026-12-11
### Added
- **ULR & Material Lifecycle API:** `ulr_summary` on `GET /api/v1/materials` & `GET /api/v1/materials/{source_id}`, `GET /api/v1/materials/{source_id}/ulr`, `DELETE /api/v1/materials/{source_id}`, and `GET /api/v1/ulr/concepts` (`backend/app/services/ulr_query.py`, `backend/app/api/routes/ulr.py`).
- **Learning & BLOL API:** `LearningAPIService` (`backend/app/services/learning_api_service.py`) and `backend/app/api/routes/learn.py` exposing `POST /api/v1/learn/explain`, `POST /api/v1/learn/define`, `POST /api/v1/learn/quiz`, `POST /api/v1/learn/quiz/{id}/submit` (deterministic `AssessmentService` grading), and `GET /api/v1/learn/history`.
- **Revision & AI Status API:** `backend/app/api/routes/revision.py` (`POST /api/v1/revision/plan`, `GET /api/v1/revision/plans`) and `backend/app/api/routes/ai_status.py` (`GET /api/v1/ai/status`).
- **Frontend Integration:** Connected `DashboardView.vue`, `LibraryView.vue`, `PracticeView.vue`, and `RevisionView.vue` to live ULR, Explain, Quiz, Assessment, and Revision APIs (`frontend/src/services/api.ts`, `frontend/src/stores/app.ts`).

## [Stage 5.3] - 2026-12-11
### Added
- `GET /api/v1/materials` endpoint in `backend/app/api/routes/ingestion.py` returning owner-scoped `MaterialStatusResponse` items with `created_at`.
- Backend ownership, auth, and upload validation tests in `backend/tests/test_materials_api.py`.
- Aligned `frontend/src/services/api.ts` and `frontend/src/stores/app.ts` with exact backend `TokenResponse`, `UserMeResponse`, `MaterialUploadResponse`, and `MaterialStatusResponse` schemas, request timeouts, `ErrorResponse` field-level error parsing, and `401` session expiration handling.
- Added Vue Router auth guards (`requiresAuth` on `/materials`, `guestOnly` on `/login` and `/register`, session restoration via `initSession()`).
- Connected `MaterialsView.vue` (25 MB / allowed-format client validation, multipart upload, real material list, details modal, refresh) and `DashboardView.vue` to live backend endpoints.
- Added Stage 5.3 frontend integration tests in `frontend/src/__tests__/stage5_3.spec.ts`.

## [Stage 5.2] - 2026-12-11
### Added
- Editorial Deep Forest & Warm Amber design system (`#173F38`, `#236B5E`, `#F7F7F2`, `#E6A65D`) across `frontend/src/styles/tokens.css` and `global.css`.
- Redesigned `AppShell.vue` with collapsible sidebar, mobile navigation drawer, top search/status/notifications/profile bar, help modal, and `ToastContainer.vue`.
- Redesigned `DashboardView.vue` with editorial hero banner, `01 Knowledge Library` / `02 Practice & Revision` illustrated cards, honest empty-state metrics, adaptive pathway rows, quick actions, `My Materials`, and `System Health`.
- Integrated `katex` via `KatexFormula.vue` across `LibraryView.vue`, `ExploreView.vue` (`/explore`), and `PracticeView.vue`.
- Wired `LoginView.vue`, `RegisterView.vue`, `MaterialsView.vue`, and `SettingsView.vue` to `/api/v1/auth/*`, `/api/v1/materials/*`, and `/api/v1/health/ready`.

## [Stage 5.1] - 2026-12-10
### Added
- Vue 3 + TypeScript + Vite + Pinia + Vue Router foundation in `frontend/` (`VITE_API_BASE_URL=https://bridge-1-dsz5.onrender.com/api/v1`).
- Design tokens (`#F7F8F7`, `#347D78`, Inter), `AppShell`, `DashboardView` (`/api/v1/health` check), 7 placeholder views, ESLint, and Vitest tests.
- Removed `[tool.vercel]` Python entrypoint from `pyproject.toml` and configured `frontend/vercel.json` for `npm run build` -> `dist`.

## [Stage 4 - Unit 4.1.2] - 2026-12-08
### Added
- Model qualification probes, deterministic ranking, circuit-breaker cooldowns, and automatic fallback in `GeminiModelRegistry` and `GeminiAIProvider`.
- `docs/ai/google-model-research.md`, `docs/ai/model-registry-and-fallback.md`, and `backend/tests/test_fallback_unit4_1_2.py`.

## [Stage 4 - Unit 4.1.1] - 2026-12-08
### Added
- Reusable educational prompt architecture (`backend/app/ai/prompts/`: `system.py`, `templates.py`, `examples.py`, `eval_harness.py`) and `docs/ai/prompt-engineering.md`.
- `GeminiAIProvider` refinements: `HttpOptions` timeout, `agenerate_structured` async support, `ProviderCallMetadata` token/latency tracking, `BLOL-A007` safety-block error, and `gemini_only` model-family policy.

## [Stage 4 - Unit 4.1] - 2026-12-08
### Added
- `google-genai` SDK integration: `GeminiModelRegistry` and `GeminiAIProvider` (`backend/app/ai/`).
- `GEMINI_API_KEY` (`SecretStr`) configuration in `core/config.py` and `.env.example`.
- `docs/ai-architecture.md` and `backend/tests/test_gemini_unit4_1.py`.

## [Stage 3 - Cycle 4] - 2026-12-08
### Added
- `ContextRetrievalService`, `AssessmentService`, `RevisionPlanningService`, and `LearningOrchestrator`.
- End-to-end learner workflow & adversarial black-box tests (`test_cycle4_e2e_adversarial.py`, 88 passed, 1 skipped).
- Pre-Cycle-4 and Final Stage 3 black-box audits under `docs/audits/`.

## [Stage 3 - Cycle 3] - 2026-12-08
### Added
- `LocalObjectStorage`, file validation (`validate_upload`), format extractors (`PDFExtractor`, `DOCXExtractor`, `TextMarkdownExtractor`, `ImageExtractor` + `TesseractOCRAdapter`), deterministic segmentation, versioned ULR (`schema.py`, `builder.py`, `validator.py`), `MaterialIngestionService`, and fail-closed `/api/v1/materials/*` routes.

## [Stage 3 - Cycle 2] - 2026-12-08
### Added
- PostgreSQL + SQLAlchemy 2.x async infrastructure (`backend/app/db/base.py`, `session.py`, `models.py`).
- Ownership-aware repositories (`backend/app/repositories/domain.py`) and `ObjectStorageInterface` (`backend/app/services/storage_service.py`).
- Alembic configuration and `0001_initial_schema` migration (`alembic.ini`, `backend/alembic/`).
- `GET /api/v1/health/ready` readiness endpoint and Cycle 2 unit/integration tests.

## [Stage 3 - Cycle 1] - 2026-12-07
### Added
- FastAPI backend foundation under `backend/app/`: `main.py`, `core/config.py`, `core/logging.py`, `core/exceptions.py`, `schemas/common.py`, `middleware/request_id.py`, `api/router.py`, `api/routes/health.py`.
- `.env.example` with safe placeholder configuration.
- `backend/tests/test_health.py`, `test_config.py`, `test_exceptions.py` (13 new tests; 72 total passing).

## [Stage 2] - 2026-12-07
### Added
- Formal BLOL v0.1 specification, grammar reference, type system, registry, execution, security, session/event, and storage docs under `docs/`.
- `backend/app/bridge_language/`: `errors.py`, `types.py`, `ast.py`, `lexer.py`, `parser.py`, `registry.py`, `validator.py`, `planner.py`, `models.py`, `providers.py`, `storage.py`, `handlers.py`, `executor.py`.
- `backend/tests/bridge_language/` test suite (50 tests, 94% statement coverage).
- Forensic audit remediations (`BUG-003` task lifecycle state machine, `BUG-004` `RefExpr` option/target validation, `BUG-005` runtime `ArtifactHandle` type enforcement) and `[project]` metadata in `pyproject.toml`.
- `scripts/blol_health_check.py` executable verification script.
