# 11 — Cost & Performance Engineering

- **Small Batches (4–8 slots):** Reduces output-token truncation and retry waste while raising per-question reasoning quality.
- **Model-Adaptive Profiles (`economy`, `standard`, `advanced`):** `prompt_builder.py` trims `excluded_questions` (10 vs 20) and `avoid_prompts` (10 vs 24) on `economy` models, while `ENHANCED_REASONING` is gated to `advanced` models in `templates.py`.
- **Zero Extra LLM Calls for Verification:** SymPy math checks, MCQ structural checks, lexical/structural deduplication, and weighted rubric scoring run deterministically in Python (`< 5 ms` per candidate).
