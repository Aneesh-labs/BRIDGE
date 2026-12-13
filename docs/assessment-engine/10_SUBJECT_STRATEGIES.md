# 10 — Subject-Aware Assessment Strategies

`backend/app/assessment/strategies/` detects the academic subject (`detect_subject_domain`) and selects a `SubjectStrategy`:

| Subject | Priority Archetypes | SymPy Verification | Key Distractor Rules |
| :--- | :--- | :--- | :--- |
| **Mathematics** | Multi-step numerical, counterexample, proof step, error diagnosis | Required | Algebraic/sign/root-vs-$n$ traps |
| **Physics** | Proportional scaling, multi-step numerical, causal mechanism, boundary | Required | Unit-conversion, scaling, sign errors |
| **Chemistry** | Multi-step numerical, causal mechanism, experimental design, exceptions | Required | Solute-vs-solution, limiting reagent traps |
| **Biology** | Causal mechanism, system interaction, experimental design | No | Pathway/upstream-downstream confusions |
| **Social Science** | Cause & consequence, comparative synthesis, source inference | No | Plausible non-anachronistic alternatives |
| **English** | Source inference, assumption identification, comparative synthesis | No | Too-broad, too-narrow, opposite-tone traps |
| **General (Fallback)** | Concept discrimination, causal mechanism, transfer, error diagnosis | No | Parallel grammatical & conceptual distractors |
