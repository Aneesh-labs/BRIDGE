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
    version="2.0.0",
    operation="QUIZ",
    task="Generate non-duplicate, source-grounded assessment questions (conceptual, factual, application, numerical, multi-step, misconception) with verified answers and plausible distractors.",
    required_inputs=("source_label", "count"),
    optional_inputs=("types", "difficulty", "sources", "outline", "equations"),
    constraints=(
        "Exactly one unambiguously correct answer for single-answer MCQs.",
        "Use plausible distractors based on common misconceptions; avoid answer leakage.",
        "Every question MUST include a source_reference, concept, category, difficulty, and explanation.",
        "Do not generate duplicate questions or questions unsupported by the supplied source.",
    ),
    output_schema_hint='{"source_label": str, "difficulty": str, "questions": [{"question_id": str, "question_type": "mcq"|"short_answer"|"numerical"|"true_false", "category": "conceptual"|"factual"|"application"|"numerical"|"multi_step"|"misconception", "difficulty": "easy"|"medium"|"hard", "concept": str, "source_reference": str, "prompt": str, "options": [str], "correct_answer": str, "explanation": str}]}',
)

ANALYZE_NOTES_TEMPLATE = PromptTemplate(
    prompt_id="bridge.analyze_notes",
    version="2.0.0",
    operation="ANALYZE_NOTES",
    task="Produce deeply analytical, source-grounded study notes capturing central ideas, definitions, terminology, laws, equations with variable meanings, derivations, worked examples, relationships, misconceptions, and exam points.",
    required_inputs=("filename", "document_context"),
    optional_inputs=("focus_sections",),
    constraints=(
        "Preserve the source's exact meaning, equations, and page/section provenance.",
        "Clearly distinguish source-derived facts from any supplementary explanation.",
        "Never invent facts, equations, or citations not supported by the document_context.",
    ),
    output_schema_hint='{"title": str, "central_idea": str, "definitions": [{"term": str, "statement": str, "source_ref": str}], "terminology": [{"term": str, "meaning": str}], "principles_and_laws": [{"name": str, "statement": str, "source_ref": str}], "equations": [{"expression": str, "variables": [str], "usage": str, "source_ref": str}], "derivations": [{"title": str, "steps": [str]}], "examples": [{"title": str, "walkthrough": str, "source_ref": str}], "important_facts": [str], "concept_relationships": [{"from": str, "relation": str, "to": str}], "common_misconceptions": [{"misconception": str, "correction": str}], "exam_points": [str], "supplementary_notes": [str]}',
)

ANALYZE_SECTION_TEMPLATE = PromptTemplate(
    prompt_id="bridge.analyze_section",
    version="2.0.0",
    operation="ANALYZE_SECTION",
    task="Perform a first-class deep analysis of a single document section grounded in its text and surrounding document outline.",
    required_inputs=("section", "document_outline"),
    optional_inputs=("key_equations",),
    constraints=(
        "Ground every claim in the section text and document_outline.",
        "Do not output a generic template; reflect the actual mechanisms, equations, and examples in this section.",
        "Never fabricate equations or unsupported claims.",
    ),
    output_schema_hint='{"section_id": str, "title": str, "source_location": str, "core_objective": str, "key_concepts": [str], "detailed_explanation": str, "logical_structure": [str], "important_relationships": [str], "equations_and_examples": [{"item": str, "explanation": str}], "prerequisites": [str], "connections_to_other_sections": [str], "potential_misunderstandings": [str], "understanding_questions": [{"question": str, "expected_insight": str}]}',
)

_TEMPLATES: dict[str, PromptTemplate] = {
    "EXPLAIN": EXPLAIN_TEMPLATE,
    "DEFINE": DEFINE_TEMPLATE,
    "QUIZ": QUIZ_TEMPLATE,
    "ANALYZE_NOTES": ANALYZE_NOTES_TEMPLATE,
    "ANALYZE_SECTION": ANALYZE_SECTION_TEMPLATE,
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
