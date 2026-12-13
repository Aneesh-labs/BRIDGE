# 09 — Difficulty Calibration & Cognitive Distribution

## Difficulty Bands (`DifficultyBand`)
Default target distribution across the blueprint:
- **Medium (40%):** Conceptual understanding and standard multi-step application in novel contexts.
- **Hard (40%):** Multi-concept synthesis, error diagnosis, boundary conditions, and inverse reasoning.
- **Very Challenging (20%):** Counterexamples, proof-step justification, exception handling, and system-level transfer.

## Bloom Cognitive Distribution (`BloomLevel`)
Pure `remember` recall is excluded from default blueprint weights in favor of `understand`, `apply`, `analyze`, and `evaluate`, weighted per subject strategy (`strategies/registry.py`).
