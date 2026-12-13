# 02 — Source Content Classification & Exercise Exclusion Inventory

## Purpose
Prevent textbook exercises, in-text checkpoint questions, end-of-chapter review problems, and answer keys from leaking into question-generation context or being copied into BRIDGE's Practice bank.

## Implementation
- `backend/app/assessment/source/provenance.py`: `SourceProvenance` tracks `source_id`, `filename`, `section_id`, `section_title`, `page_number`, `segment_id`, and `section_path`.
- `backend/app/assessment/source/classifier.py`: Deterministic classifier assigning one of 13 `SourceContentType` values:
  - **Instructional (eligible for generation):** `THEORY`, `DEFINITION`, `THEOREM`, `LAW`, `FORMULA`, `WORKED_EXAMPLE`, `TABLE`, `DIAGRAM_DESCRIPTION`, `OTHER`.
  - **Excluded assessment content:** `IN_TEXT_QUESTION`, `EXERCISE_QUESTION`, `END_OF_CHAPTER_QUESTION`, `ANSWER_KEY`.
- `backend/app/assessment/source/exercise_inventory.py`: `build_exercise_inventory(hdoc)` partitions a `HierarchicalDocument`, splits individual excluded textbook questions into `ExcludedExerciseItem` records with provenance, and provides `to_filtered_context_dict()` so LLM prompts receive only instructional sections while the Originality Engine (Unit 5) checks candidates against `excluded_prompt_texts()`.
