# Session, Task, and Event Model

Structured educational state objects:
- `LearningSession`: Owned by `user_id`, tracks `session_id`, `status` (`active`, `closed`), timestamps.
- `LearningTask`: Scoped to a `LearningSession` and `user_id`, tracks `task_id`, `blol_source_hash`, `execution_plan_id`, `status`.
- `SourceContext`: Explicit bounded source material excerpts and provenance (`material_id`, `pages`, `excerpts`).
- `ModelInvocation`: Provider-independent record of AI call (`provider`, `model_id`, `capabilities`, `latency_ms`, `status`).
- `InteractionEvent`: Immutable audit event linking `event_id`, `user_id`, `session_id`, `task_id`, `operation`, `input_refs`, `output_ref`, `validation_state`, `execution_state`, `correlation_id`.
- `AssessmentAttempt`, `FeedbackArtifact`, `LearningProgressEvent`.

**Context Isolation:** A task receives only the `SourceContext` and `Artifact` references explicitly passed in its BLOL script and authorized for `user_id`.
