"""Separately managed few-shot examples for EXPLAIN, DEFINE, and QUIZ."""

from __future__ import annotations

FEW_SHOT_EXAMPLES: dict[str, str] = {
    "EXPLAIN": (
        'Example (insufficient source in STRICT_SOURCE):\n'
        '{"topic": "Quantum Tunneling", "style": "conceptual", "depth": "introductory", '
        '"summary": "The supplied source does not cover Quantum Tunneling; cannot provide source-grounded claims.", '
        '"sections": ["Limitation: No supporting material found in the provided source."], '
        '"included_elements": [], "grounded": false}'
    ),
    "DEFINE": (
        'Example (formal definition):\n'
        '{"term": "Entropy", "formal": true, '
        '"definition": "A thermodynamic state function measuring the number of microscopic configurations corresponding to a macroscopic state.", '
        '"prerequisites": ["macrostate", "microstate"], '
        '"examples": ["Gas expanding into a vacuum increases accessible microstates."]}'
    ),
    "QUIZ": (
        'Example (MCQ with misconception distractor):\n'
        '{"source_label": "Newton Second Law", "difficulty": "medium", "questions": [{'
        '"question_id": "q_1", "question_type": "mcq", '
        '"prompt": "If net force on an object doubles while mass stays constant, what happens to acceleration?", '
        '"options": ["It doubles", "It halves", "It stays constant", "It quadruples"], '
        '"correct_answer": "It doubles", '
        '"explanation": "From F = m*a, acceleration is directly proportional to net force when mass is constant."}]}'
    ),
}
