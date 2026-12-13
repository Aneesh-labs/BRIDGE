# 07 — Independent Quality Evaluator

Evaluates every generated candidate (`backend/app/assessment/evaluation/`) against a 100-point weighted rubric:

| Dimension | Weight |
| :--- | :--- |
| Conceptual Depth | 20 |
| Originality | 20 |
| Source Grounding | 20 |
| Distractor Quality | 15 |
| Clarity & Unambiguity | 10 |
| Cognitive Rigor | 10 |
| Pedagogical Explanation | 5 |

## Thresholds & Hard Rejection Overrides
- `80–100`: `ACCEPT` (`>= 90` priority bank tier)
- `70–79`: `REPAIR` (sent to bounded Targeted Repair, max 2 attempts)
- `< 70`: `REJECT`
- **Hard Rejection Overrides:** Failed originality/exercise check, `< 4` distinct options, `correct_answer` not in `options`, or failed academic verification always force `REJECT`.
