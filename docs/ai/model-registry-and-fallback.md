# Model Registry, Qualification, and Fallback Architecture

## 1. Qualification Lifecycle
`DISCOVERED -> METADATA_VERIFIED -> QUALIFIED` (or `unavailable` / `unsupported` / `failed_qualification`), cached with a configurable TTL (`300s` default).

## 2. Deterministic Ranking & Family Policy
- Default policy: `gemini_only` (Gemma models are excluded unless `any_compatible` is explicitly configured).
- Ranking order: `qualified` > `metadata_verified`, `stable` > `preview` > `experimental`, `gemini` > `gemma`, lower `measured_latency_ms`, higher `output_token_limit`, `model_id`.

## 3. Error Classification & Circuit Breaker
- **Fail Fast (No Fallback):** `401`/`403` auth errors, `400` invalid request, `BLOL-A007` safety/empty response.
- **Immediate Fallback:** `404 NOT_FOUND` -> marks model `unavailable` with 60s cooldown, moves to next candidate.
- **Bounded Retry + Fallback:** `429` rate limit, `500`/`502`/`503`/`504`, `TimeoutError`.
