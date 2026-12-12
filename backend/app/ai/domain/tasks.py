"""BRIDGE Learning Task Registry."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .requests import ResponseFormatType


class TaskDefinition(BaseModel):
    task_id: str
    display_name: str
    description: str
    required_capabilities: tuple[str, ...] = ()
    required_input_modalities: tuple[str, ...] = ("text",)
    required_output_format: ResponseFormatType = "json"
    min_context_tokens: int = 4096
    recommended_max_output_tokens: int = 4096
    supports_streaming: bool = True
    fallback_permitted_default: bool = False
    transmits_source_material: bool = True
    validation_profile: Literal["strict_schema", "ulr_grounded", "freeform"] = "strict_schema"


class TaskRegistry:
    """Central registry of BRIDGE learning operations independent of provider adapters."""

    def __init__(self, tasks: list[TaskDefinition] | None = None) -> None:
        self._tasks: dict[str, TaskDefinition] = {}
        for task in tasks or []:
            self.register(task)

    def register(self, task: TaskDefinition) -> None:
        self._tasks[task.task_id] = task

    def get(self, task_id: str) -> TaskDefinition | None:
        return self._tasks.get(task_id)

    def list_tasks(self) -> list[TaskDefinition]:
        return list(self._tasks.values())

    def has(self, task_id: str) -> bool:
        return task_id in self._tasks


DEFAULT_TASK_REGISTRY = TaskRegistry(
    [
        TaskDefinition(
            task_id="general_explanation",
            display_name="Concept explanation",
            description="Explain a concept clearly with intuitive framing and examples.",
            required_capabilities=("structured_output",),
            required_input_modalities=("text",),
            required_output_format="json",
            min_context_tokens=8192,
            recommended_max_output_tokens=4096,
        ),
        TaskDefinition(
            task_id="section_analysis",
            display_name="Section analysis",
            description="Understand the structure, key concepts, and equations of a textbook section.",
            required_capabilities=("structured_output",),
            required_input_modalities=("text",),
            required_output_format="json",
            min_context_tokens=16384,
            recommended_max_output_tokens=4096,
            validation_profile="ulr_grounded",
        ),
        TaskDefinition(
            task_id="notes_reconstruction",
            display_name="Notes reconstruction",
            description="Transform source material into structured summaries, formulas, and definitions.",
            required_capabilities=("structured_output",),
            required_input_modalities=("text",),
            required_output_format="json",
            min_context_tokens=32768,
            recommended_max_output_tokens=8192,
            validation_profile="ulr_grounded",
        ),
        TaskDefinition(
            task_id="mathematical_reasoning",
            display_name="Mathematical reasoning",
            description="Solve and explain mathematical problems with LaTeX preservation.",
            required_capabilities=("structured_output",),
            required_input_modalities=("text",),
            required_output_format="json",
            min_context_tokens=16384,
            recommended_max_output_tokens=4096,
        ),
        TaskDefinition(
            task_id="quiz_generation",
            display_name="Quiz generation",
            description="Produce reliable structured assessments grounded in uploaded material.",
            required_capabilities=("structured_output",),
            required_input_modalities=("text",),
            required_output_format="json",
            min_context_tokens=32768,
            recommended_max_output_tokens=8192,
        ),
        TaskDefinition(
            task_id="image_learning",
            display_name="Image-based learning",
            description="Interpret visual learning content, diagrams, and handwritten notes.",
            required_capabilities=("vision", "structured_output"),
            required_input_modalities=("text", "image"),
            required_output_format="json",
            min_context_tokens=16384,
            recommended_max_output_tokens=4096,
        ),
        TaskDefinition(
            task_id="concept_conversation",
            display_name="Concept conversation",
            description="Interactive exploration and follow-up dialogue around a concept.",
            required_capabilities=("streaming",),
            required_input_modalities=("text",),
            required_output_format="text",
            min_context_tokens=16384,
            recommended_max_output_tokens=2048,
            validation_profile="freeform",
        ),
        TaskDefinition(
            task_id="revision_planning",
            display_name="Revision planning",
            description="Generate spaced-recall revision schedules and topic priorities.",
            required_capabilities=("structured_output",),
            required_input_modalities=("text",),
            required_output_format="json",
            min_context_tokens=8192,
            recommended_max_output_tokens=2048,
        ),
        TaskDefinition(
            task_id="knowledge_connections",
            display_name="Concept connections",
            description="Identify prerequisites and relationships between concepts across materials.",
            required_capabilities=("structured_output",),
            required_input_modalities=("text",),
            required_output_format="json",
            min_context_tokens=16384,
            recommended_max_output_tokens=4096,
            validation_profile="ulr_grounded",
        ),
        TaskDefinition(
            task_id="practice_evaluation",
            display_name="Practice evaluation",
            description="Evaluate student responses and provide targeted diagnostic feedback.",
            required_capabilities=("structured_output",),
            required_input_modalities=("text",),
            required_output_format="json",
            min_context_tokens=8192,
            recommended_max_output_tokens=2048,
        ),
    ]
)
