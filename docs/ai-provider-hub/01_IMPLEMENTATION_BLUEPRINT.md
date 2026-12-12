# 01 — BRIDGE AI Provider & Model Hub Implementation Blueprint

## 1. Target Architecture
BRIDGE separates **learning orchestration** (ULR, BLOL, DocumentAnalysisService, LearningAPIService) from **provider execution**:

```text
FastAPI Routes -> Learning Services -> AI Gateway -> Routing Engine (Task Registry + User Preferences + Compatibility + Fallback)
                                           |
                                           +--> Gemini Adapter (google-genai)
                                           +--> Anthropic Adapter (httpx async REST)
                                           +--> OpenRouter Adapter (httpx async REST)
```

## 2. Module Boundaries (`backend/app/ai/`)
- `domain/`: `NormalizedModel`, `ModelCapabilities` (tri-state `supported`/`unsupported`/`unknown`), `PricingInfo`, `NormalizedAIRequest`, `NormalizedAIResponse`, `StreamEvent`, `TaskDefinition`, `TaskRegistry`, `AIHubError` taxonomy.
- `providers/`: `AIProviderAdapter` protocol + `AdapterRegistry` + `gemini/adapter.py`, `anthropic/adapter.py`, `openrouter/adapter.py`.
- `credentials/`: `EnvelopeEncryptionService` (AES-256-GCM with per-credential random 256-bit DEK, master-key-wrapped DEK, AAD binding `user_id|connection_id|provider`, key versioning & rotation) + `CredentialService`.
- `catalogue/`: `ModelCatalogueService` (normalisation, verified `FREE` classification, stale-cache preservation, provider refresh).
- `routing/`: `CompatibilityEngine`, `RoutingEngine` (deterministic scoring & precedence: explicit request -> task override -> task auto -> compatible default -> global auto -> fail), `FallbackEngine` (BYOK-only, never silent paid BRIDGE fallback).
- `gateway/`: `AIGatewayService` (bridge between `AIProvider` / learning services and BYOK/BRIDGE-managed execution, timeouts, retries, usage recording, circuit-breaker health).

## 3. Database Schema (Alembic `0003_add_ai_provider_hub.py`)
1. `ai_provider_connections` (`id`, `user_id`, `provider_id`, `display_name`, `status`, `last_validated_at`, `last_used_at`, `metadata`)
2. `ai_credentials` (`id`, `connection_id`, `ciphertext`, `nonce`, `wrapped_dek`, `algorithm`, `key_version`, `key_id`, `rotated_at`)
3. `ai_model_catalog` (`id`, `provider_id`, `model_id`, `display_name`, `organization`, `context_window`, `max_output_tokens`, `capabilities`, `input_modalities`, `output_modalities`, `pricing`, `free_status`, `availability`, `lifecycle`, `last_refreshed_at`)
4. `ai_model_preferences` (`id`, `user_id`, `scope`, `task_id`, `provider_id`, `model_id`, `selection_mode`)
5. `ai_routing_preferences` (`id`, `user_id`, `routing_mode`, `fallback_policy`, `provider_priority`, `prefer_free`, `allow_paid`, `unknown_price_policy`, `max_estimated_cost_usd`)
6. `ai_usage_events` (`id`, `user_id`, `request_id`, `task_id`, `provider_id`, `model_id`, `input_tokens`, `output_tokens`, `total_tokens`, `estimated_cost_usd`, `cost_source`, `duration_ms`, `status`, `retry_count`, `fallback_used`)
7. `ai_audit_events` (`id`, `user_id`, `event_type`, `provider_id`, `connection_id`, `details`)

## 4. API Contracts (`/api/v1/ai/*`)
- Connections: `GET/POST /connections`, `POST /connections/{id}/test`, `PUT /connections/{id}/credential`, `DELETE /connections/{id}`
- Catalogue: `GET /models`, `GET /models/{provider}/{model_id:path}`, `POST /models/refresh`, `GET /models/refresh-status`
- Preferences & Compatibility: `GET /preferences`, `PUT /preferences/default`, `PUT/DELETE /preferences/tasks/{task_id}`, `GET /tasks`, `GET /tasks/{task_id}`, `POST /compatibility/check`
- Routing: `GET/PUT /routing/preferences`, `POST /routing/preview`
- Usage: `GET /usage/summary`, `GET /usage/events`, `GET /usage/by-provider`, `GET /usage/by-task`

## 5. Sequential Execution Plan
1. Stage 1: Core AI domain contracts & Task Registry
2. Stage 2 & 3: Model Catalogue + Gemini, Anthropic, OpenRouter adapters
3. Stage 4: Envelope Encryption & Credential Service
4. Stage 5: DB Models, Alembic migration `0003`, & `/api/v1/ai/*` routes
5. Stage 6 & 7: Compatibility, Routing, Fallback, & Unified AI Gateway
6. Stages 8–11: Frontend `Settings -> AI & Models` (Overview, Connections, Model Explorer, Task Models, Routing, Usage)
7. Stage 12: Migrate Learning Services (`DocumentAnalysisService`, `LearningAPIService`, `RevisionPlanner`) to Gateway
8. Stage 13: Full test suite, security checks, browser QA, docs, & commits
