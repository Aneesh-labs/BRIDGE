# BRIDGE Prompt Engineering Architecture (Stage 4, Unit 4.1.1)

## 1. Architecture
- **Shared System Instruction (`backend/app/ai/prompts/system.py`):** Defines BRIDGE's educational identity, anti-hallucination rules, untrusted-material security boundary, and explicit `STRICT_SOURCE` vs. `SOURCE_ASSISTED` grounding modes.
- **Operation Templates (`backend/app/ai/prompts/templates.py`):** Versioned, immutable `PromptTemplate` definitions for `EXPLAIN` (`bridge.explain@1.0.0`), `DEFINE` (`bridge.define@1.0.0`), and `QUIZ` (`bridge.quiz@1.0.0`).
- **Few-Shot Examples (`backend/app/ai/prompts/examples.py`):** Stored separately from core templates to demonstrate schema compliance and uncertainty handling.
- **Evaluation Harness (`backend/app/ai/prompts/eval_harness.py`):** Deterministic regression checks for prompt construction, grounding modes, and prompt-injection fencing.

## 2. Provider Refinements
- **Timeout:** `HttpOptions(timeout=int(timeout_seconds * 1000))` passed to `genai.Client`.
- **Async:** `GeminiAIProvider.agenerate_structured()` uses `client.aio.models.generate_content()` + `asyncio.sleep()`.
- **Model Family Policy:** `classify_model_family()` distinguishes `gemini` vs. `gemma` vs. `other`, supporting `gemini_only` or `any_compatible`.
- **Safety & Tokens:** Safety-blocked/empty responses raise `BLOL-A007`; `usage_metadata` token counts and `duration_ms` are captured in `ProviderCallMetadata`.
