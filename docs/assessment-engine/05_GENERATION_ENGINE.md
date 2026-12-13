# 05 — Cost-Aware Small-Batch Candidate Generation

## Why Small Batches?
Generating 26 MCQs in one LLM response causes attention decay, intra-batch repetition, and shallow recall. Partitioning the `1.3x–1.5x` candidate pool into batches of **4–8 blueprint slots** (`batch_manager.py`) yields higher reasoning fidelity at lower per-call output-token risk.

## Model-Adaptive Prompting
- Preserves the `CURATE_QUIZ_BATCH` operation contract in `backend/app/ai/prompts/templates.py` and AI Gateway routing (`quiz_generation`).
- `prompt_builder.py` adapts `excluded_questions` and `avoid_prompts` budgets for `economy`, `standard`, and `advanced` profiles.
- `CandidateGenerator` assigns temporary `cand_b{batch}_{idx}` IDs; permanent `q_id` / `a_id` identifiers are assigned **only after** deduplication, quality evaluation, and academic verification (Unit 8).
