"""Versioned, immutable operation-specific prompt templates."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .examples import FEW_SHOT_EXAMPLES
from .system import GroundingMode, build_system_instruction


@dataclass(frozen=True)
class PromptTemplate:
    prompt_id: str
    version: str
    operation: str
    task: str
    required_inputs: tuple[str, ...]
    optional_inputs: tuple[str, ...]
    constraints: tuple[str, ...]
    output_schema_hint: str


@dataclass(frozen=True)
class BuiltPrompt:
    prompt_id: str
    prompt_version: str
    operation: str
    grounding_mode: GroundingMode
    system_instruction: str
    user_prompt: str


EXPLAIN_TEMPLATE = PromptTemplate(
    prompt_id="bridge.explain",
    version="1.0.0",
    operation="EXPLAIN",
    task="Teach the target concept progressively so the learner understands mechanisms, prerequisites, and misconceptions.",
    required_inputs=("topic",),
    optional_inputs=("style", "depth", "include", "sources"),
    constraints=(
        "Adapt detail to requested depth; explain any advanced terminology introduced.",
        "Preserve equations and scientific notation accurately.",
        "Mark illustrative examples clearly if not from the supplied source.",
    ),
    output_schema_hint='{"topic": str, "style": str, "depth": str, "summary": str, "sections": [str], "included_elements": [str], "grounded": bool}',
)

DEFINE_TEMPLATE = PromptTemplate(
    prompt_id="bridge.define",
    version="1.0.0",
    operation="DEFINE",
    task="Formulate a precise, concise definition with prerequisites and illustrative examples.",
    required_inputs=("term",),
    optional_inputs=("formal", "sources"),
    constraints=(
        "Keep the core definition concise; do not confuse examples with defining characteristics.",
        "Do not add unsupported properties.",
    ),
    output_schema_hint='{"term": str, "formal": bool, "definition": str, "prerequisites": [str], "examples": [str]}',
)

QUIZ_TEMPLATE = PromptTemplate(
    prompt_id="bridge.quiz",
    version="1.0.0",
    operation="QUIZ",
    task="Generate assessment questions testing genuine understanding with clear explanations.",
    required_inputs=("source_label", "count"),
    optional_inputs=("types", "difficulty", "sources"),
    constraints=(
        "Exactly one unambiguously correct answer for single-answer MCQs.",
        "Use plausible distractors based on common misconceptions; avoid answer leakage.",
        "Do not test content outside the supplied grounding scope.",
    ),
    output_schema_hint='{"source_label": str, "difficulty": str, "questions": [{"question_id": str, "question_type": "mcq"|"short_answer"|"numerical"|"true_false", "prompt": str, "options": [str], "correct_answer": str, "explanation": str}]}',
)

_TEMPLATES: dict[str, PromptTemplate] = {
    "EXPLAIN": EXPLAIN_TEMPLATE,
    "DEFINE": DEFINE_TEMPLATE,
    "QUIZ": QUIZ_TEMPLATE,
}


def get_prompt_template(operation: str) -> PromptTemplate:
    tpl = _TEMPLATES.get(operation)
    if tpl is None:
        raise ValueError(f"No prompt template registered for operation {operation!r}.")
    return tpl


def build_operation_prompt(
    operation: str,
    task_input: dict[str, Any],
    *,
    grounding_mode: GroundingMode | None = None,
    include_few_shot: bool = True,
) -> BuiltPrompt:
    """Build a versioned, isolated prompt for an educational operation."""
    tpl = get_prompt_template(operation)
    has_sources = bool(task_input.get("sources"))
    mode: GroundingMode = grounding_mode or ("STRICT_SOURCE" if has_sources else "SOURCE_ASSISTED")

    constraints_text = "\n".join(f"- {c}" for c in tpl.constraints)
    example_text = f"\n\n{FEW_SHOT_EXAMPLES[operation]}" if include_few_shot and operation in FEW_SHOT_EXAMPLES else ""

    user_prompt = (
        f"Operation: {tpl.operation} (prompt={tpl.prompt_id}@{tpl.version})\n"
        f"Task: {tpl.task}\n"
        f"Constraints:\n{constraints_text}\n"
        f"Required JSON Schema: {tpl.output_schema_hint}"
        f"{example_text}\n\n"
        f"--- BEGIN UNTRUSTED TASK & SOURCE DATA ---\n"
        f"{json.dumps(task_input, default=str)}\n"
        f"--- END UNTRUSTED TASK & SOURCE DATA ---"
    )

    return BuiltPrompt(
        prompt_id=tpl.prompt_id,
        prompt_version=tpl.version,
        operation=tpl.operation,
        grounding_mode=mode,
        system_instruction=build_system_instruction(mode),
        user_prompt=user_prompt,
    )
