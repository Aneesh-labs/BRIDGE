# BRIDGE — AI Intelligence, Document Analysis & Performance Overhaul Report

## 1. Forensic Root-Cause Findings
1. **Per-request `GeminiModelRegistry` + blocking `models.list()` (`backend/app/ai/gemini_provider.py`, `backend/app/services/learning_api_service.py`):**
   Every request created a fresh `GeminiAIProvider` and `GeminiModelRegistry()`, forcing a synchronous `client.models.list()` call and losing all 404/cooldown memory across requests (causing up to 10 candidate fallbacks × retries per request).
2. **Thinking-token exhaustion (`backend/app/ai/gemini_provider.py`):**
   Thinking models consumed `thoughts_token_count` out of `max_output_tokens`, causing empty or mid-string truncated JSON responses (`JSONDecodeError` / `BLOL-A007`).
3. **2-step sequential Quiz BLOL execution (`backend/app/services/learning_api_service.py`):**
   `QUIZ` executed `EXPLAIN` followed sequentially by `QUIZ`, doubling LLM round-trips.
4. **Flattened document context & missed multi-line PDF headings (`backend/app/ingestion/doc_intelligence.py`, `backend/app/services/context_retrieval.py`):**
   `pymupdf` emits multi-line page blocks, so single-line heading checks collapsed multi-section PDFs into 1 section, and `ContextRetrievalService.retrieve()` was capped at `4000` chars / `10` items.

## 2. Implemented Improvements
- **Instrumentation (`backend/app/core/perf.py`):** Added `PerformanceTrace` recording `total_ms`, `extraction_ms`, `segmentation_ms`, `section_detection_ms`, `retrieval_ms`, `validation_ms`, `db_ms`, `llm_calls`, `model_id`, `per_call_latencies_ms`, `input_tokens`, `output_tokens`, `retries`, `fallbacks`, and `cache_hit` without logging secrets.
- **Shared Registry Cache & Thinking Budget (`backend/app/ai/gemini_registry.py`, `backend/app/ai/gemini_provider.py`):** Added process-wide `get_shared_gemini_registry()` (15-min TTL) so `models.list()` runs once per key, prioritized Gemini 4 models, increased `max_output_tokens` to `4096`, stripped markdown code fences, and set `ThinkingConfig(thinking_budget=0)` for fast, untruncated structured JSON.
- **Hierarchical Document Intelligence (`backend/app/ingestion/doc_intelligence.py`):** Added `HierarchicalDocument` + `SectionNode` with line-level heading detection, page-range tracking, equation/definition extraction, and `(source_id, content_hash)` caching; expanded `ContextRetrievalService` defaults to `12000` chars / `30` items.
- **Notes, Parallel Section, & Quiz Intelligence (`backend/app/services/document_analysis_service.py`, `backend/app/ai/prompts/templates.py`, `backend/app/api/routes/learn.py`):**
  - `POST /api/v1/learn/analyze-notes` (1 LLM call + PostgreSQL `NotesAnalysis` cache)
  - `POST /api/v1/learn/analyze-sections` (concurrent `asyncio.gather` with `Semaphore(4)` + PostgreSQL `SectionAnalysis` cache)
  - `POST /api/v1/learn/quiz` (single-call grounded `agenerate_structured`, prompt deduplication, `source_reference`, `concept`, `category`)

## 3. Reproducible Benchmark & Quality Evaluation (`test_quality_and_benchmark.py`, `test_intelligence_pipeline.py`)
| Metric | Before (Legacy Path) | After (Overhauled Pipeline) |
|---|---|---|
| Model discovery per request | 1 `models.list()` per call | **0** after initial cache warm (`get_shared_gemini_registry`) |
| Quiz LLM calls | 2 sequential (`EXPLAIN` + `QUIZ`) | **1** single async call |
| Notes repeat request | Recomputed every time | **0 LLM calls** (`cache_hit=True`) |
| 3–4 Section Analysis | Sequential (`N × latency`) | **Parallel `asyncio.gather`** (~1× latency; verified `<140ms` for 3×50ms simulated calls) |
| Section boundary detection (4-page PDF) | 1 collapsed section | **4** accurate `SectionNode`s (`total_pages=4`) |
| Equation preservation | Partial | **100%** preserved in `all_equations` (`F = m * a`, `E = m * c^2`) |
| Duplicate quiz questions | Unfiltered | **Deduplicated** with `source_reference` & `concept` |
| Live Gemini `EXPLAIN`/`DEFINE`/`QUIZ` | Truncated / empty on `512`–`1024` tokens | **8/8 passed** (with `thinking_budget=0`) |
