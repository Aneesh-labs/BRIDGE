# 00 — Current Assessment Architecture & Defect Audit

**Date:** 2026-12-13
**Scope:** Forensic audit of BRIDGE's pre-engine question generation, validation, storage, practice selection, and grading paths prior to Assessment Intelligence Engine 1.0.

---

## 1. Answers to the 16 Critical Inspection Questions

1. **Where are questions generated during Analyse Notes?**
   - Synchronous / direct path: `DocumentAnalysisService.analyze_material_full()` in `backend/app/services/document_analysis_service.py` (lines 485–695), specifically `_run_quiz_batch(1, 26)` and `_run_quiz_batch(2, 26)` (lines 582–608).
   - Durable background workflow path: `MapReduceJobRunner.run_job()` in `backend/app/services/map_reduce_analysis.py` (lines 515–593), running `CURATE_QUIZ_BATCH` for `b_idx in (1, 2)` with `count=26`.

2. **How are `CURATE_QUIZ_BATCH` prompts constructed?**
   - Defined as `CURATE_QUIZ_BATCH_TEMPLATE` in `backend/app/ai/prompts/templates.py` (lines 227–244) and rendered via `build_operation_prompt()` (lines 286–315) using `UNIVERSAL_CORE` (+ `ENHANCED_REASONING` only when `profile == "advanced"`).
   - `task_input` contains `filename`, `batch_index`, `count=26`, and `document_context` (`HierarchicalDocument.to_shared_context_dict(max_sections=60, max_chars_per_section=3000)` in `document_analysis_service.py` or `2200` in `map_reduce_analysis.py`).

3. **How is `MaterialQuizBank` structured and stored?**
   - Stored as a `LearningArtifact` row (`backend/app/db/models.py`) with `artifact_type="MaterialQuizBank"`.
   - `content` JSONB structure:
     ```json
     {
       "_cache_key": "mat_quiz50:{source_id}:{content_hash}",
       "source_id": "<uuid>",
       "filename": "<filename>",
       "question_count": 50,
       "questions": [
         {
           "question_id": "Q1_01",
           "answer_id": "A1_01",
           "question_type": "mcq",
           "prompt": "...",
           "options": ["...", "...", "...", "..."],
           "correct_answer": "...",
           "concept": "...",
           "explanation": "...",
           "source_ref": "...",
           "source_id": "...",
           "filename": "..."
         }
       ]
     }
     ```
   - Note: `map_reduce_analysis.py` stores both `q_id` and `question_id` (`f"q_{idx_num}"`) plus `source_reference`, whereas `document_analysis_service.py` stores `question_id`, `answer_id`, `source_ref`, `source_id`, `filename`.

4. **How are `q_id` and `a_id` assigned and used?**
   - Prompts ask the LLM to invent `q_id` (e.g. `Q1_01`) and `a_id` (e.g. `A1_01`).
   - `document_analysis_service.py` maps `raw_q.get("q_id")` -> `question_id` and `raw_q.get("a_id")` -> `answer_id`.
   - `map_reduce_analysis.py` preserves `q_id`/`a_id` and sets `question_id = f"q_{idx_num}"`.
   - In `create_practice_session()` (lines 747–765), `QuizArtifact` validates `question_id`, `question_type`, `prompt`, `options`, `correct_answer`, `explanation`, and copies `answer_id`, `concept`, and `source_reference` into `full_content["questions"]`.

5. **How does Practice load and serve questions?**
   - `POST /api/v1/learn/practice/session` (`backend/app/api/routes/learn.py:320`) calls `DocumentAnalysisService.create_practice_session()`.
   - It fetches up to 100 recent `LearningArtifact` rows for the user, selects the first matching `MaterialQuizBank` per `source_id`, shuffles the combined pool with `random.Random()`, slices `[:min(count, len(shuffled))]`, and persists a `QuizArtifact` row.
   - `frontend/src/views/PracticeView.vue` renders `questions` using radio buttons bound to `answers[q.question_id]` with `:value="opt"`.

6. **How does grading work in `AssessmentService` and `PracticeView.vue`?**
   - `POST /api/v1/learn/quiz/{quiz_artifact_id}/submit` (`learn.py:363`) validates the `QuizArtifact` and calls `AssessmentService.evaluate_submission()` (`backend/app/services/assessment_service.py:38–120`).
   - For `mcq` and `true_false`, grading compares `submitted.strip().lower() == expected.strip().lower()` against `q.correct_answer`.
   - Therefore, `q.correct_answer` MUST be an exact verbatim match to one of `q.options`, and `q.options` must contain 4 distinct strings!

7. **How are textbook exercises/backside questions currently handled?**
   - **Not separated at all.** `HierarchicalDocument.to_shared_context_dict()` sends all sections (theory, worked examples, in-text questions, end-of-chapter exercises, answer keys) verbatim into `document_context`.
   - Only a single prompt instruction says *"exclude or substantially reframe backside textbook exercises"*, with zero deterministic detection or exclusion.

8. **Why do near-duplicate questions (e.g. Q3/Q18, Q13/Q14) currently survive?**
   - Deduplication in both `document_analysis_service.py:630-633` and `map_reduce_analysis.py:569-572` is strictly:
     ```python
     norm = " ".join(prompt.lower().split())
     if norm in seen_prompts:
         continue
     ```
   - Any variation in wording, punctuation, numerical values, or variable names bypasses `seen_prompts` completely. There is no lexical similarity (Jaccard/n-gram), structural fingerprinting, concept quota, or semantic duplicate check.

9. **Why do mathematically invalid questions (e.g. perfect square $n$ vs $\sqrt{n}$) survive?**
   - There is zero deterministic mathematical verification. No SymPy parsing or evaluation runs on generated stems, options, or answers.
   - Even worse, if `correct not in options`, both services execute:
     ```python
     if correct not in options:
         options[0] = correct
     ```
     which silently overwrites `options[0]` without checking whether `options` becomes duplicated or `correct_answer` is mathematically sound.

10. **How are custom topic quizzes (`QUIZ` operation) generated vs. material bank quizzes?**
    - Custom topic quizzes in `PracticeView.vue` call `POST /api/v1/learn/quiz` using `QUIZ_TEMPLATE` (`bridge.quiz@2.0.0`), whereas `Analyse Notes` builds `MaterialQuizBank` via `CURATE_QUIZ_BATCH`.

11. **What AI Gateway routing is used for `CURATE_QUIZ_BATCH`?**
    - `backend/app/ai/gateway/service.py:411` maps `"CURATE_QUIZ_BATCH": "quiz_generation"`.
    - `required_capabilities=("reasoning", "structured_json")`.

12. **What batch size is currently requested per LLM call?**
    - `count=26` in two sequential calls (2 x 26 = 52 raw candidates for 50 final questions).
    - Asking for 26 complex MCQs in a single JSON response degrades reasoning depth, increases repetition within the batch, and encourages shallow recall or textbook copying.

13. **Is there any difficulty calibration or cognitive (Bloom) distribution enforcement?**
    - Only a passive text hint in `CURATE_QUIZ_BATCH_TEMPLATE` (`20% foundational, 30% conceptual, 30% application/numerical, 20% analytical`). Nothing parses, measures, or enforces difficulty or Bloom levels.

14. **Is there any quality scoring or targeted repair loop?**
    - None. Every non-empty 2+-option dict up to 50 items is accepted unconditionally.

15. **How is `MaterialQuizBank` cached and versioned?**
    - Cache key is `mat_quiz50:{source_id}:{hdoc.content_hash}`. There is no `engine_version`, `schema_version`, difficulty breakdown, quality metadata, or non-destructive regeneration/versioning.

16. **What does the frontend show for `MaterialQuizBank`?**
    - `MaterialsView.vue` and `PracticeView.vue` display `question_bank_count` (e.g., `50 MCQs`), with no visibility into difficulty distribution, quality/verification status, or engine version.

---

## 2. Confirmed Defect Cases (Captured as Regression Fixtures)

| Case | Defect Pattern | Root Cause in Current Pipeline |
| :--- | :--- | :--- |
| **Case A (Q3 / Q18)** | Two questions test the exact same concept/formula with nearly identical scenario & structure (e.g. two % m/m concentration calculation MCQs with swapped solute masses). | No concept allocation cap, no structural fingerprint, no lexical/semantic dedup. |
| **Case B (Q13 / Q14)** | Two questions in the same bank have near-duplicate wording/paraphrase asking the same underlying question. | `seen_prompts` only checks exact lowercased whitespace-normalized equality. |
| **Case C (Perfect Square $n$ vs $\sqrt{n}$)** | Question asks for a condition/expression involving $\sqrt{n}$ (or $n$ being a perfect square) where the stated `correct_answer` or `explanation` confuses $n$ with $\sqrt{n}$, or `options[0] = correct` corrupts options. | No SymPy verification, no option-uniqueness check, no answer-option-explanation consistency check. |
