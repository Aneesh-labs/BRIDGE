# 14 — Testing Strategy

Assessment Intelligence Engine 1.0 is covered by deterministic, non-live pytest suites:
- `backend/tests/test_assessment_audit_fixtures.py` — Case A, B, C fixtures & `AssessmentService` grading contract
- `backend/tests/test_assessment_source_classifier.py` — 13-type source classification & exercise exclusion inventory
- `backend/tests/test_assessment_blueprint.py` — Subject detection, 18 archetypes, concept quotas, 1.3–1.5x pool
- `backend/tests/test_assessment_candidate_generation.py` — Small-batch generation & temporary candidate IDs
- `backend/tests/test_assessment_originality.py` — Exact, lexical, structural (Case A), near-duplicate (Case B), and textbook exercise exclusion
- `backend/tests/test_assessment_quality_evaluator.py` — 100-point rubric & hard rejection overrides
- `backend/tests/test_assessment_verification.py` — SymPy math check (Case C), 4-option uniqueness, option-shuffle preservation
- `backend/tests/test_assessment_engine_e2e.py` — End-to-end filtering & honest shortfall reporting
- `backend/tests/test_assessment_versioning.py` — Non-destructive bank versioning
- `backend/tests/test_assessment_benchmark.py` — Benchmark metrics verification
