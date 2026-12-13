# 08 — Academic Answer Verification

`backend/app/assessment/verification/` guarantees every accepted MCQ is structurally sound and mathematically consistent:

1. **MCQ Structural Validator (`mcq_validator.py`):** Requires 4 non-empty, case-insensitively distinct options and exact membership of `correct_answer` in `options` (eliminating legacy `options[0] = correct` silent corruption).
2. **SymPy Deterministic Math Checker (`mathematics.py`):** Parses LaTeX/Unicode arithmetic and `sqrt(...)` claims via SymPy (`sympify`, never `eval`/`exec`) to catch errors such as Case C (`sqrt(16) = 16`).
3. **Explanation Consistency (`explanation_validator.py`):** Ensures non-empty pedagogical explanations without contradictory equations.
4. **Answer-Preserving Option Shuffle:** Deterministic `shuffle_options_preserving_answer()` preserves exact string agreement with `AssessmentService.evaluate_submission()`.
