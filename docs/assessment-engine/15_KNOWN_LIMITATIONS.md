# 15 — Known Limitations

1. **Symbolic Math Scope:** `mathematics.py` verifies ground arithmetic, algebraic equalities, and `sqrt(...)` expressions via SymPy without arbitrary `eval`/`exec`. Complex multi-variable calculus proofs still rely on LLM reasoning and rubric evaluation.
2. **Source Exercise Detection:** `classifier.py` uses deterministic heading and formatting patterns (`Exercises`, `Check Your Progress`, `Answer Key`, numbered question lists); unlabeled inline questions inside dense prose paragraphs may still require prompt-level originality constraints.
3. **LLM-Dependent Shortfall:** If a live model returns fewer valid non-duplicate questions than `target_count`, the engine reports `insufficient_valid_count=True` honestly rather than padding with weak questions.
