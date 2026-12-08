# BLOL v0.1 Type System

## Fundamental Types
- Primitives: `String`, `Int`, `Float`, `Bool`, `Range<Int>`, `Enum[...]`
- Typed References: `MaterialRef`, `ConceptRef`, `LearnerRef`, `SessionRef`, `AssessmentRef`, `ArtifactHandle<T>`
- Concrete Artifacts: `ExplanationArtifact`, `DefinitionArtifact`, `DerivationArtifact`, `SolutionArtifact`, `ComparisonArtifact`, `SummaryArtifact`, `QuizArtifact`, `AssessmentArtifact`, `EvaluationArtifact`, `RevisionArtifact`, `PlanArtifact`, `VisualArtifact`
- Composite: `List<T>`, `Record<...>`, `Union[...]`

## Artifact vs. ArtifactHandle Distinction
- An operation returns a concrete artifact (e.g., `ExplanationArtifact`).
- `artifact("id")` constructs an `ArtifactHandle<AnyArtifact>` (a reference to an externally persisted artifact).
- Concrete artifacts are **not** subtypes of `ArtifactHandle<T>`. Operations that accept both declare `Union[ExplanationArtifact, ArtifactHandle[ExplanationArtifact]]` explicitly.
