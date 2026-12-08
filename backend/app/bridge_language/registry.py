"""BLOL Operation Registry and Operation Specifications."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal

from .errors import SemanticError, UnknownOperationError, UnsupportedOperationError
from .types import (
    ASSESSMENT_ARTIFACT,
    ASSESSMENT_REF_TYPE,
    BOOL_TYPE,
    COMPARISON_ARTIFACT,
    CONCEPT_REF_TYPE,
    DEFINITION_ARTIFACT,
    DERIVATION_ARTIFACT,
    EVALUATION_ARTIFACT,
    EXPLANATION_ARTIFACT,
    FLOAT_TYPE,
    INT_RANGE_TYPE,
    INT_TYPE,
    LEARNER_REF_TYPE,
    MATERIAL_REF_TYPE,
    PLAN_ARTIFACT,
    QUIZ_ARTIFACT,
    REVISION_ARTIFACT,
    SOLUTION_ARTIFACT,
    STRING_TYPE,
    SUMMARY_ARTIFACT,
    VISUAL_ARTIFACT,
    ArtifactType,
    BLOLType,
    RecordType,
    enum_of,
    list_of,
    make_handle,
    union_of,
)

INTERNAL_CAPABILITIES: tuple[str, ...] = (
    "RETRIEVE_SOURCE",
    "LOAD_LEARNER_CONTEXT",
    "SELECT_MODEL",
    "BUILD_CONTEXT",
    "VALIDATE_OUTPUT",
    "SAVE_ARTIFACT",
    "UPDATE_PROGRESS",
    "RECORD_INTERACTION",
)


@dataclass(frozen=True)
class ArgSpec:
    name: str
    blol_type: BLOLType
    required: bool = True
    min_length: int | None = None


@dataclass(frozen=True)
class PropertySpec:
    name: str
    blol_type: BLOLType
    required: bool = False
    default: Any = None
    min_value: int | float | None = None
    max_value: int | float | None = None
    min_length: int | None = None


@dataclass(frozen=True)
class OperationSpec:
    op_id: str
    version: str
    implemented: bool
    arg_specs: tuple[ArgSpec, ...]
    property_specs: dict[str, PropertySpec]
    output_type: ArtifactType
    required_permissions: tuple[str, ...]
    required_capabilities: tuple[str, ...]
    execution_mode: Literal["ai", "deterministic", "hybrid"]
    ulr_access: Literal["none", "read", "propose_write"]
    description: str


OperationHandler = Callable[..., Any]


@dataclass
class _RegistryEntry:
    spec: OperationSpec
    handler: OperationHandler | None = None


class OperationRegistry:
    """Central registry of BLOL operations, contracts, and controlled handlers."""

    def __init__(self) -> None:
        self._entries: dict[tuple[str, str], _RegistryEntry] = {}
        self._latest_versions: dict[str, str] = {}

    def register(
        self,
        spec: OperationSpec,
        handler: OperationHandler | None = None,
    ) -> None:
        if not spec.op_id or not spec.op_id.isupper():
            raise SemanticError(
                f"Operation ID {spec.op_id!r} must be non-empty uppercase.",
                code="BLOL-O003",
            )
        key = (spec.op_id, spec.version)
        if key in self._entries:
            raise SemanticError(
                f"Duplicate operation registration for {spec.op_id}@{spec.version}.",
                code="BLOL-O004",
                operation=spec.op_id,
            )
        if spec.implemented and handler is None:
            # Allow registration of spec before handler binding, but validate at runtime.
            pass
        self._entries[key] = _RegistryEntry(spec=spec, handler=handler)
        self._latest_versions[spec.op_id] = spec.version

    def register_handler(
        self,
        op_id: str,
        handler: OperationHandler,
        version: str | None = None,
    ) -> None:
        spec = self.get_spec(op_id, version=version)
        key = (spec.op_id, spec.version)
        self._entries[key].handler = handler

    def get_spec(self, op_id: str, version: str | None = None) -> OperationSpec:
        resolved_version = version or self._latest_versions.get(op_id)
        if resolved_version is None or (op_id, resolved_version) not in self._entries:
            raise UnknownOperationError(
                f"Unknown BLOL operation {op_id!r}"
                + (f" (version {version})" if version else "")
                + ".",
                code="BLOL-O001",
                operation=op_id,
                hint="Check the operation name against the BLOL Operation Registry.",
            )
        return self._entries[(op_id, resolved_version)].spec

    def get_handler(self, op_id: str, version: str | None = None) -> OperationHandler:
        spec = self.get_spec(op_id, version=version)
        entry = self._entries[(spec.op_id, spec.version)]
        if not spec.implemented or entry.handler is None:
            raise UnsupportedOperationError(
                f"Operation {spec.op_id}@{spec.version} is specified but not implemented in this runtime.",
                code="BLOL-O002",
                operation=spec.op_id,
            )
        return entry.handler

    def is_implemented(self, op_id: str, version: str | None = None) -> bool:
        spec = self.get_spec(op_id, version=version)
        entry = self._entries[(spec.op_id, spec.version)]
        return spec.implemented and entry.handler is not None

    def list_operations(self) -> list[OperationSpec]:
        return [
            self._entries[(op_id, ver)].spec
            for op_id, ver in sorted(self._latest_versions.items())
        ]


def build_default_specs() -> list[OperationSpec]:
    """Return the 12 canonical BLOL v0.1 operation specifications."""
    source_ref_union = union_of(MATERIAL_REF_TYPE, CONCEPT_REF_TYPE)
    explain_target_union = union_of(
        STRING_TYPE,
        CONCEPT_REF_TYPE,
        EXPLANATION_ARTIFACT,
        make_handle(EXPLANATION_ARTIFACT),
    )
    quiz_source_union = union_of(
        MATERIAL_REF_TYPE,
        CONCEPT_REF_TYPE,
        EXPLANATION_ARTIFACT,
        SUMMARY_ARTIFACT,
        make_handle(EXPLANATION_ARTIFACT),
        make_handle(SUMMARY_ARTIFACT),
        STRING_TYPE,
    )

    return [
        # --- Implemented Vertical Slice (Stage 2) ---
        OperationSpec(
            op_id="EXPLAIN",
            version="1.0.0",
            implemented=True,
            arg_specs=(ArgSpec("target", explain_target_union, required=True),),
            property_specs={
                "using": PropertySpec("using", list_of(source_ref_union)),
                "for": PropertySpec("for", LEARNER_REF_TYPE),
                "style": PropertySpec(
                    "style",
                    enum_of(("conceptual", "intuitive", "rigorous", "practical")),
                    default="conceptual",
                ),
                "depth": PropertySpec(
                    "depth",
                    enum_of(("introductory", "intermediate", "advanced")),
                    default="intermediate",
                ),
                "include": PropertySpec(
                    "include",
                    list_of(enum_of(("derivation", "examples", "analogies", "summary"))),
                ),
            },
            output_type=EXPLANATION_ARTIFACT,
            required_permissions=("ai:generate",),
            required_capabilities=("reasoning",),
            execution_mode="ai",
            ulr_access="read",
            description="Generate a source-grounded, learner-tailored explanation.",
        ),
        OperationSpec(
            op_id="DEFINE",
            version="1.0.0",
            implemented=True,
            arg_specs=(
                ArgSpec("target", union_of(STRING_TYPE, CONCEPT_REF_TYPE), required=True),
            ),
            property_specs={
                "using": PropertySpec("using", list_of(source_ref_union)),
                "for": PropertySpec("for", LEARNER_REF_TYPE),
                "formal": PropertySpec("formal", BOOL_TYPE, default=False),
            },
            output_type=DEFINITION_ARTIFACT,
            required_permissions=("ai:generate",),
            required_capabilities=("reasoning",),
            execution_mode="ai",
            ulr_access="propose_write",
            description="Provide a precise formal/informal definition and prerequisites.",
        ),
        OperationSpec(
            op_id="QUIZ",
            version="1.0.0",
            implemented=True,
            arg_specs=(ArgSpec("source", quiz_source_union, required=True),),
            property_specs={
                "count": PropertySpec(
                    "count", INT_TYPE, default=5, min_value=1, max_value=50
                ),
                "types": PropertySpec(
                    "types",
                    list_of(enum_of(("mcq", "short_answer", "numerical", "true_false"))),
                ),
                "difficulty": PropertySpec(
                    "difficulty",
                    enum_of(("easy", "medium", "hard", "adaptive")),
                    default="adaptive",
                ),
                "for": PropertySpec("for", LEARNER_REF_TYPE),
            },
            output_type=QUIZ_ARTIFACT,
            required_permissions=("ai:generate", "assessment:create"),
            required_capabilities=("reasoning", "structured_json"),
            execution_mode="ai",
            ulr_access="read",
            description="Generate validated practice questions from a concept, material, or artifact.",
        ),
        # --- Specified (Unimplemented in Stage 2) ---
        OperationSpec(
            op_id="DERIVE",
            version="1.0.0",
            implemented=False,
            arg_specs=(
                ArgSpec("target", union_of(STRING_TYPE, CONCEPT_REF_TYPE), required=True),
            ),
            property_specs={
                "from": PropertySpec("from", list_of(union_of(CONCEPT_REF_TYPE, STRING_TYPE))),
                "using": PropertySpec("using", list_of(source_ref_union)),
                "verify_steps": PropertySpec("verify_steps", BOOL_TYPE, default=True),
            },
            output_type=DERIVATION_ARTIFACT,
            required_permissions=("ai:generate", "math:compute"),
            required_capabilities=("reasoning", "symbolic_math"),
            execution_mode="hybrid",
            ulr_access="read",
            description="Step-by-step mathematical or logical derivation.",
        ),
        OperationSpec(
            op_id="SOLVE",
            version="1.0.0",
            implemented=False,
            arg_specs=(
                ArgSpec("problem", union_of(STRING_TYPE, make_handle()), required=True),
            ),
            property_specs={
                "method": PropertySpec("method", enum_of(("algebraic", "numerical", "integration_by_parts", "symbolic"))),
                "show_steps": PropertySpec("show_steps", BOOL_TYPE, default=True),
                "verify": PropertySpec("verify", BOOL_TYPE, default=True),
                "variables": PropertySpec("variables", RecordType()),
            },
            output_type=SOLUTION_ARTIFACT,
            required_permissions=("math:compute",),
            required_capabilities=("symbolic_math",),
            execution_mode="deterministic",
            ulr_access="read",
            description="Deterministic or hybrid mathematical problem solving.",
        ),
        OperationSpec(
            op_id="COMPARE",
            version="1.0.0",
            implemented=False,
            arg_specs=(
                ArgSpec(
                    "targets",
                    list_of(union_of(STRING_TYPE, CONCEPT_REF_TYPE)),
                    required=True,
                    min_length=2,
                ),
            ),
            property_specs={
                "using": PropertySpec("using", list_of(source_ref_union)),
                "dimensions": PropertySpec("dimensions", list_of(STRING_TYPE)),
                "for": PropertySpec("for", LEARNER_REF_TYPE),
            },
            output_type=COMPARISON_ARTIFACT,
            required_permissions=("ai:generate",),
            required_capabilities=("reasoning",),
            execution_mode="ai",
            ulr_access="read",
            description="Structured side-by-side comparison of two or more concepts.",
        ),
        OperationSpec(
            op_id="SUMMARISE",
            version="1.0.0",
            implemented=False,
            arg_specs=(
                ArgSpec(
                    "source",
                    union_of(MATERIAL_REF_TYPE, EXPLANATION_ARTIFACT, make_handle()),
                    required=True,
                ),
            ),
            property_specs={
                "focus": PropertySpec("focus", STRING_TYPE),
                "format": PropertySpec(
                    "format",
                    enum_of(("bullets", "structured_outline", "executive")),
                    default="structured_outline",
                ),
                "max_length": PropertySpec("max_length", INT_TYPE, min_value=50, max_value=5000),
            },
            output_type=SUMMARY_ARTIFACT,
            required_permissions=("ai:generate", "material:read"),
            required_capabilities=("reasoning",),
            execution_mode="ai",
            ulr_access="none",
            description="Structured summary of a learning material or artifact.",
        ),
        OperationSpec(
            op_id="ASSESS",
            version="1.0.0",
            implemented=False,
            arg_specs=(
                ArgSpec(
                    "target",
                    union_of(CONCEPT_REF_TYPE, MATERIAL_REF_TYPE, list_of(CONCEPT_REF_TYPE)),
                    required=True,
                ),
            ),
            property_specs={
                "for": PropertySpec("for", LEARNER_REF_TYPE),
                "count": PropertySpec("count", INT_TYPE, default=10, min_value=1, max_value=100),
                "time_limit_mins": PropertySpec("time_limit_mins", INT_TYPE, min_value=1, max_value=240),
            },
            output_type=ASSESSMENT_ARTIFACT,
            required_permissions=("ai:generate", "assessment:create"),
            required_capabilities=("reasoning", "structured_json"),
            execution_mode="ai",
            ulr_access="read",
            description="Construct and administer a formal assessment.",
        ),
        OperationSpec(
            op_id="EVALUATE",
            version="1.0.0",
            implemented=False,
            arg_specs=(
                ArgSpec(
                    "target",
                    union_of(QUIZ_ARTIFACT, ASSESSMENT_ARTIFACT, ASSESSMENT_REF_TYPE),
                    required=True,
                ),
            ),
            property_specs={
                "responses": PropertySpec("responses", union_of(RecordType(), make_handle()), required=True),
                "for": PropertySpec("for", LEARNER_REF_TYPE),
                "rubric": PropertySpec(
                    "rubric",
                    enum_of(("strict", "partial_credit", "diagnostic")),
                    default="partial_credit",
                ),
            },
            output_type=EVALUATION_ARTIFACT,
            required_permissions=("assessment:evaluate",),
            required_capabilities=("reasoning",),
            execution_mode="hybrid",
            ulr_access="read",
            description="Evaluate learner responses against an assessment or quiz.",
        ),
        OperationSpec(
            op_id="REVISE",
            version="1.0.0",
            implemented=False,
            arg_specs=(
                ArgSpec(
                    "source",
                    union_of(
                        EVALUATION_ARTIFACT,
                        QUIZ_ARTIFACT,
                        list_of(CONCEPT_REF_TYPE),
                    ),
                    required=True,
                ),
            ),
            property_specs={
                "for": PropertySpec("for", LEARNER_REF_TYPE),
                "focus": PropertySpec(
                    "focus",
                    enum_of(("weak_concepts", "spaced_repetition", "full_review")),
                    default="weak_concepts",
                ),
                "time_budget_mins": PropertySpec("time_budget_mins", INT_TYPE, min_value=5, max_value=480),
            },
            output_type=REVISION_ARTIFACT,
            required_permissions=("ai:generate", "learner:read"),
            required_capabilities=("reasoning",),
            execution_mode="ai",
            ulr_access="read",
            description="Targeted remediation and revision activities.",
        ),
        OperationSpec(
            op_id="PLAN",
            version="1.0.0",
            implemented=False,
            arg_specs=(
                ArgSpec("goal", union_of(STRING_TYPE, list_of(CONCEPT_REF_TYPE)), required=True),
            ),
            property_specs={
                "exam_date": PropertySpec("exam_date", STRING_TYPE),
                "hours_per_day": PropertySpec("hours_per_day", FLOAT_TYPE, min_value=0.25, max_value=16.0),
                "for": PropertySpec("for", LEARNER_REF_TYPE),
                "using": PropertySpec("using", list_of(source_ref_union)),
            },
            output_type=PLAN_ARTIFACT,
            required_permissions=("ai:generate", "learner:read"),
            required_capabilities=("reasoning",),
            execution_mode="hybrid",
            ulr_access="read",
            description="Generate a personalized study schedule toward an exam or goal.",
        ),
        OperationSpec(
            op_id="VISUALISE",
            version="1.0.0",
            implemented=False,
            arg_specs=(
                ArgSpec(
                    "target",
                    union_of(STRING_TYPE, CONCEPT_REF_TYPE, EXPLANATION_ARTIFACT, make_handle()),
                    required=True,
                ),
            ),
            property_specs={
                "kind": PropertySpec(
                    "kind",
                    enum_of(("graph", "flowchart", "concept_map")),
                    default="concept_map",
                ),
                "domain": PropertySpec("domain", INT_RANGE_TYPE),
            },
            output_type=VISUAL_ARTIFACT,
            required_permissions=("math:compute",),
            required_capabilities=("symbolic_math",),
            execution_mode="hybrid",
            ulr_access="read",
            description="Produce a structured diagram or mathematical plot specification.",
        ),
    ]


def create_default_registry() -> OperationRegistry:
    """Create a registry populated with all 12 BLOL v0.1 operation specs (no runtime handlers)."""
    registry = OperationRegistry()
    for spec in build_default_specs():
        registry.register(spec)
    return registry
