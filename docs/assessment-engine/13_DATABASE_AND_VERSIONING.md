# 13 — Database & Non-Destructive Bank Versioning

## Historical Preservation
- `MaterialQuizBank` artifacts are stored as immutable `LearningArtifact` rows in PostgreSQL.
- `QuestionBankRepository` (`backend/app/assessment/repositories/question_bank_repository.py`) tracks `bank_version`, `engine_version`, `subject_domain`, `difficulty_distribution`, `insufficient_valid_count`, `shortfall_reason`, and `average_quality_score`.
- Regenerating a bank increments `bank_version` without deleting historical `MaterialQuizBank` rows or breaking completed `QuizArtifact` / `AssessmentEvaluation` sessions.

## API & Frontend Exposure
- `GET /api/v1/materials` (`MaterialStatusResponse`) exposes `bank_version`, `engine_version`, `difficulty_distribution`, `insufficient_valid_count`, and `shortfall_reason`.
- `MaterialsView.vue` and `PracticeView.vue` display bank version, verified MCQ count, and question difficulty tags.
