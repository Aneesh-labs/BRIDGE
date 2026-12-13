# 03 — Assessment Blueprint Engine

The Assessment Blueprint Engine (`backend/app/assessment/planning/blueprint_engine.py`) plans an entire question bank **before** any LLM generation call runs.

## Key Design
- **Overgeneration Pool:** Targets `1.3x–1.5x` candidates (default `1.4x`, i.e. 70 candidates for a 50-question bank) so downstream Originality, Quality Evaluation, and Answer Verification can reject defective items without falling short or padding with weak questions.
- **Concept Allocation:** `concept_allocator.py` extracts concepts, formulas, and definitions from `MaterialKnowledge` and instructional sections, assigning round-robin quotas so no single concept monopolizes the bank.
- **Small Batches:** Enforces `batch_size` between 4 and 8 slots per generation call.
