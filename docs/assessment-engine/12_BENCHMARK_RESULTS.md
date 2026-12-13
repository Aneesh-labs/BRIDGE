# 12 — Benchmark Results

`backend/app/assessment/metrics/benchmark.py` (`evaluate_bank_quality`) measures:
- `originality_rate` (target `1.0` across accepted bank + excluded textbook exercises)
- `verification_pass_rate` (target `1.0` for MCQ structure, SymPy math, and explanation consistency)
- `distinct_concepts` & `concept_coverage_ratio`
- `difficulty_spread` (`medium`, `hard`, `very_challenging`)
- `average_quality_score`

Confirmed regression fixtures (`backend/tests/fixtures/assessment_defects.py`):
- **Case A (Q3/Q18):** Detected as structural/lexical duplicate (`originality_rate < 1.0` on legacy bank, `1.0` after Assessment Engine filtering).
- **Case B (Q13/Q14):** Detected as near-duplicate paraphrase.
- **Case C (Perfect square $n$ vs $\sqrt{n}$):** Caught by SymPy + MCQ validator (`verification_pass_rate < 1.0` on legacy bank, `1.0` after filtering).
