# 06 — Global Originality & Deduplication Engine

Replaces naive `" ".join(prompt.lower().split())` with a four-stage global detector (`backend/app/assessment/originality/`):

1. **Exact Normalized Check:** Strips LaTeX delimiters, punctuation, and extra whitespace.
2. **Textbook Exercise Exclusion Check:** Compares every candidate against `ExerciseExclusionInventory.excluded_prompt_texts()` to block copied or lightly paraphrased backside questions.
3. **Lexical Similarity:** Combines stopword-filtered, number-skeletonized token Jaccard (`0.65`) with character 4-gram Jaccard (`0.35`).
4. **Structural Fingerprint & Semantic Overlap:** Detects parameter-swapped clones (Case A: Q3/Q18) via `<num>`-skeletonized tokens + concept/answer anchors, and catches near-paraphrases (Case B: Q13/Q14).
