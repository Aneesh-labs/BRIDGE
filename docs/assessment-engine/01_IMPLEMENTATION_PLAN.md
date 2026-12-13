# 01 — BRIDGE Assessment Intelligence Engine 1.0 Implementation Plan

## Objective
Replace the 2x26 single-shot `CURATE_QUIZ_BATCH` pipeline with a multi-stage, model-adaptive, academically verified **Assessment Intelligence Engine 1.0** under `backend/app/assessment/`, while preserving existing Practice API contracts, `q_id`/`a_id` conventions, historical banks, and quiz sessions.

## Sequential 10-Unit Plan

| Unit | Deliverable | Key Modules |
| :--- | :--- | :--- |
| **1** | Audit, Defect Analysis & Regression Fixtures | `docs/assessment-engine/00_CURRENT_ASSESSMENT_ARCHITECTURE.md`, `01_IMPLEMENTATION_PLAN.md`, `backend/tests/fixtures/assessment_defects.py`, `backend/tests/test_assessment_audit_fixtures.py` |
| **2** | Source Content Classification & Exercise Exclusion Inventory | `backend/app/assessment/source/{classifier,exercise_inventory,provenance}.py` |
| **3** | Assessment Blueprint, Subject Strategies & 18-Archetype Library | `backend/app/assessment/domain/{models,schemas,enums,blueprint}.py`, `planning/{blueprint_engine,concept_allocator,archetype_selector}.py`, `strategies/*.py` |
| **4** | Cost-Aware Small-Batch Candidate Generation (1.3–1.5x pool, 4–8/batch) | `backend/app/assessment/generation/{candidate_generator,batch_manager,prompt_builder}.py` + `templates.py` updates |
| **5** | Global Originality & Deduplication Engine | `backend/app/assessment/originality/{normalizer,lexical_similarity,structural_fingerprint,duplicate_detector,semantic_judge}.py` |
| **6** | Independent Quality Evaluator & Weighted Rubric | `backend/app/assessment/evaluation/{examiner,rubric,quality_scorer}.py` |
| **7** | Academic Answer Verification (SymPy + MCQ + Distractors + Grading Check) | `backend/app/assessment/verification/{answer_verifier,mathematics,mcq_validator,explanation_validator}.py` |
| **8** | Diversity-Aware Selection, Bounded Repair (<=2), Stable IDs & Pipeline Wiring | `backend/app/assessment/selection/{bank_selector,repair}.py`, `backend/app/services/assessment_engine.py`, `document_analysis_service.py`, `map_reduce_analysis.py` |
| **9** | Bank Versioning, Repository & Practice/Materials UI Integration | `backend/app/assessment/repositories/question_bank_repository.py`, `frontend/src/views/{PracticeView,MaterialsView}.vue` |
| **10** | Quality Benchmark Harness, Full Documentation & Regression Suite | `backend/app/assessment/metrics/benchmark.py`, `eval_harness.py`, `docs/assessment-engine/02..15*.md`, `README.md`, `CURRENT_STAGE.md`, `FEATURE_STATUS.md`, `CHANGELOG.md` |
