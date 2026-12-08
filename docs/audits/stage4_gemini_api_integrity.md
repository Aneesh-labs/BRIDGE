# Stage 4 Gemini API Integrity Audit

**Date:** 2026-12-08
**Scope:** `GeminiAIProvider`, `GeminiModelRegistry`, `Settings` (`GEMINI_API_KEY`), `LearningOrchestrator`, `OutputValidator`, and live/mocked tests.

## 1. Overall Verdict
**CONDITIONAL PASS** — Core integration, API-key isolation, dynamic model discovery, and all 3 live operations (`EXPLAIN`, `DEFINE`, `QUIZ`) work end-to-end; specific reliability, async, and token-tracking weaknesses remain.

## 2. Security Findings
- **PASS (INFO):** `GEMINI_API_KEY` is stored in Pydantic `SecretStr`, loaded only by backend `Settings`, excluded from `.env.example` and `.gitignore`, and never present in Git history (`git ls-files ".env*"` -> `.env.example` only).
- **PASS (INFO):** `_redact()` strips the secret key from error strings before raising `ProviderError`.
- **MEDIUM:** `_build_prompt()` serializes `task_input` as JSON but lacks an explicit `system_instruction` fencing untrusted `<source_document>` data and instructing uncertainty when source support is absent.

## 3. Model Discovery Findings
- **PASS (INFO):** `GeminiModelRegistry.discover_models()` queries `client.models.list()` dynamically without hardcoding model IDs. (Live test confirmed `models/gemini-2.5-flash` returned `404 NOT_FOUND`, while dynamic discovery selected `models/gemma-4-26b-a4b-it` and succeeded.)
- **LOW:** `select_model()` picks the first compatible model in list order rather than ranking by capability/latency/cost.

## 4. Operation-by-Operation Live Verification
- `EXPLAIN`: **PASS** (live `ExplanationArtifact`, `model=models/gemma-4-26b-a4b-it`)
- `DEFINE`: **PASS** (live `DefinitionArtifact`, `model=models/gemma-4-26b-a4b-it`)
- `QUIZ`: **PASS** (live `QuizArtifact`, `model=models/gemma-4-26b-a4b-it`)
- Unimplemented ops (`DERIVE`..`VISUALISE`): **Rejected** by `PermissionChecker` (`UnsupportedOperationError`).

## 5. Response Validation Findings
- **PASS (INFO):** Non-dict JSON, invalid JSON (`BLOL-A005`), and schema-invalid payloads (`OutputValidator` -> `BLOL-V002`) are rejected before persistence.
- **LOW:** Safety-blocked / empty `response.text` raises `BLOL-A005` (`invalid JSON`) rather than a dedicated safety-block error code.

## 6. Reliability & Timeout Findings
- **HIGH:** `GeminiAIProvider.__init__` accepts `timeout_seconds` and stores `self._timeout_seconds`, but never passes `http_options=genai_types.HttpOptions(timeout=...)` to `genai.Client(...)`.
- **PASS (INFO):** `401`/`403` fail immediately without retries; `429` and `500/502/503/504` use bounded retries (`max_retries=2`).

## 7. Token & Cost Management Findings
- **MEDIUM:** `ModelInvocation` does not record `input_tokens` / `output_tokens` from `response.usage_metadata`, and `GenerateContentConfig` does not set `max_output_tokens`.

## 8. Async Execution Findings
- **MEDIUM:** `GeminiAIProvider.generate_structured()` uses synchronous `self._client.models.generate_content()` and `time.sleep()`, which will block FastAPI's event loop unless wrapped in `asyncio.to_thread()` or migrated to `client.aio`.

## 9. Prioritized Corrective Actions
1. **[HIGH]** Pass `HttpOptions(timeout=int(timeout_seconds * 1000))` to `genai.Client` so request timeouts are enforced.
2. **[MEDIUM]** Add `client.aio` async support (or `asyncio.to_thread`) when invoking `GeminiAIProvider` from FastAPI async routes.
3. **[MEDIUM]** Record `usage_metadata` token counts on `ModelInvocation` and set `max_output_tokens`.
4. **[MEDIUM]** Add explicit `system_instruction` in `GenerateContentConfig` to fence untrusted source documents and enforce source-grounding uncertainty.
