# 00 — Current BRIDGE AI Architecture Map

## 1. Current AI Execution Flow
- **FastAPI Routes** (`backend/app/api/routes/learn.py`, `backend/app/api/routes/revision.py`, `backend/app/api/routes/ai_status.py`) accept authenticated requests (`get_current_user_id`).
- **Learning Services:**
  - `LearningAPIService` (`backend/app/services/learning_api_service.py`) calls `resolve_ai_provider(settings)` which instantiates `GeminiAIProvider` directly from `settings.gemini_api_key`.
  - `DocumentAnalysisService` (`backend/app/services/document_analysis_service.py`) calls `resolve_ai_provider(settings)` and runs `analyze_material_full()`, `analyze_sections()`, or `generate_quiz()` via `_call_provider_async`.
  - `LearningOrchestrator` (`backend/app/services/learning_orchestrator.py`) compiles and executes BLOL (`EXPLAIN`, `DEFINE`, `QUIZ`) through `ExecutionEngine` using the injected `AIProvider`.
- **Provider Abstraction:** `AIProvider` (`backend/app/bridge_language/providers.py`) defines a minimal `provider_name` + `generate_structured(operation, task_input, required_capabilities) -> tuple[dict, str]` contract.

## 2. Existing Gemini Integration
- `GeminiAIProvider` (`backend/app/ai/gemini_provider.py`) wraps `google.genai.Client` and `GeminiModelRegistry` (`backend/app/ai/gemini_registry.py`, cached via `get_shared_gemini_registry()`).
- Uses `ThinkingConfig(thinking_budget=0)` and `max_output_tokens=8192`.
- Versioned educational prompt templates live in `backend/app/ai/prompts/templates.py` (`EXPLAIN`, `DEFINE`, `QUIZ`, `CURATE_QUIZ_BATCH`, `CURATE_SUMMARY`, `CURATE_KNOWLEDGE`, etc.).
- Configuration lives in `backend/app/core/config.py` (`gemini_api_key`, `gemini_default_model`, `gemini_timeout_seconds`, `gemini_max_retries`).

## 3. Authentication & Database Design
- **Auth:** JWT Bearer tokens (`backend/app/core/security.py`, `backend/app/api/deps.py`) returning `user_id: uuid.UUID`.
- **Database:** SQLAlchemy 2.x async (`backend/app/db/models.py`, `backend/app/db/session.py`) with Alembic (`0001_initial_schema.py`, `0002_add_user_password_hash.py`).
- **Existing Tables:** `users`, `learner_profiles`, `learning_sessions`, `learning_tasks`, `interaction_events`, `source_records`, `learning_artifacts`.

## 4. Frontend Settings & API Client
- `frontend/src/views/SettingsView.vue` currently displays Learner Account status and Backend Diagnostics (`/api/v1/health`, `/api/v1/health/ready`).
- `frontend/src/services/api.ts` handles typed HTTP calls to `VITE_API_BASE_URL` with JWT Bearer header and `401` handling.
- `frontend/src/stores/app.ts` manages Pinia auth, materials, library, and session state.

## 5. Identified Architectural Risks
1. **Single-vendor coupling:** `learning_api_service.py` hardcodes `GeminiAIProvider`.
2. **No per-user BYOK credential isolation:** Only a single global `GEMINI_API_KEY` exists.
3. **No capability-aware routing or task overrides:** All tasks use the same default model without checking modalities, structured-output support, or context limits.
4. **No cost/usage observability per user/provider/task.**
