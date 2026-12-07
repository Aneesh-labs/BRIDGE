"""Provider-independent AI interface and deterministic Stage 2 test provider."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class AIProvider(ABC):
    """Abstract provider adapter so BLOL remains decoupled from Gemini or any single vendor."""

    @property
    @abstractmethod
    def provider_name(self) -> str: ...

    @abstractmethod
    def generate_structured(
        self,
        *,
        operation: str,
        task_input: dict[str, Any],
        required_capabilities: tuple[str, ...],
    ) -> tuple[dict[str, Any], str]:
        """Execute a bounded AI request and return (structured_payload, model_id)."""


class DeterministicFakeProvider(AIProvider):
    """Deterministic fake provider for Stage 2 unit and integration tests.

    Never makes network calls, never reads secrets, and never simulates live Gemini.
    """

    def __init__(
        self,
        *,
        model_id: str = "fake-deterministic-v1",
        simulate_error: Exception | None = None,
        malformed_payload: dict[str, Any] | None = None,
    ) -> None:
        self._model_id = model_id
        self._simulate_error = simulate_error
        self._malformed_payload = malformed_payload

    @property
    def provider_name(self) -> str:
        return "deterministic_fake"

    def generate_structured(
        self,
        *,
        operation: str,
        task_input: dict[str, Any],
        required_capabilities: tuple[str, ...],
    ) -> tuple[dict[str, Any], str]:
        if self._simulate_error is not None:
            raise self._simulate_error
        if self._malformed_payload is not None:
            return dict(self._malformed_payload), self._model_id

        if operation == "EXPLAIN":
            topic = str(task_input.get("topic", "Unknown Topic"))
            style = str(task_input.get("style", "conceptual"))
            depth = str(task_input.get("depth", "intermediate"))
            include = tuple(task_input.get("include", ()))
            grounded = bool(task_input.get("sources"))
            sections = [
                f"Core overview of {topic} ({style}, {depth}).",
                "Key principles and intuition.",
            ]
            if "derivation" in include:
                sections.append("Step-by-step derivation.")
            if "examples" in include:
                sections.append("Worked example.")
            return (
                {
                    "topic": topic,
                    "style": style,
                    "depth": depth,
                    "summary": f"Structured {depth} explanation of {topic}.",
                    "sections": sections,
                    "included_elements": list(include),
                    "grounded": grounded,
                },
                self._model_id,
            )

        if operation == "DEFINE":
            term = str(task_input.get("term", "Unknown Term"))
            formal = bool(task_input.get("formal", False))
            mode_label = "Formal" if formal else "Conceptual"
            return (
                {
                    "term": term,
                    "formal": formal,
                    "definition": f"{mode_label} definition of {term}.",
                    "prerequisites": ["foundational_concepts"],
                    "examples": [f"Example illustrating {term}."],
                },
                self._model_id,
            )

        if operation == "QUIZ":
            source_label = str(task_input.get("source_label", "General"))
            count = int(task_input.get("count", 5))
            difficulty = str(task_input.get("difficulty", "adaptive"))
            q_types = list(task_input.get("types") or ["mcq"])
            questions = []
            for idx in range(count):
                q_type = q_types[idx % len(q_types)]
                options = ("Option A", "Option B", "Option C", "Option D") if q_type == "mcq" else ()
                ans = "Option A" if q_type == "mcq" else ("42" if q_type == "numerical" else "Sample answer")
                questions.append(
                    {
                        "question_id": f"q_{idx + 1}",
                        "question_type": q_type,
                        "prompt": f"[{difficulty}] Question {idx + 1} on {source_label}.",
                        "options": list(options),
                        "correct_answer": ans,
                        "explanation": f"Explanation for question {idx + 1}.",
                    }
                )
            return (
                {
                    "source_label": source_label,
                    "difficulty": difficulty,
                    "questions": questions,
                },
                self._model_id,
            )

        raise ValueError(f"DeterministicFakeProvider does not support operation {operation!r}.")
