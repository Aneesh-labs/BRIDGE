"""BLOL static type system."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence


class BLOLType:
    """Base class for all BLOL types."""

    def is_compatible_with(self, expected: BLOLType) -> bool:
        """Return True if a value of type `self` can satisfy `expected`."""
        if isinstance(expected, UnionType):
            return any(self.is_compatible_with(opt) for opt in expected.options)
        if isinstance(expected, AnyArtifactType) and isinstance(self, ArtifactType):
            return True
        return self == expected

    def describe(self) -> str:
        return repr(self)


@dataclass(frozen=True)
class PrimitiveType(BLOLType):
    name: str  # "String", "Int", "Float", "Bool"

    def is_compatible_with(self, expected: BLOLType) -> bool:
        if isinstance(expected, PrimitiveType) and self.name == "Int" and expected.name == "Float":
            return True
        return super().is_compatible_with(expected)

    def describe(self) -> str:
        return self.name


@dataclass(frozen=True)
class RangeType(BLOLType):
    element_name: str = "Int"

    def describe(self) -> str:
        return f"Range<{self.element_name}>"


@dataclass(frozen=True)
class EnumType(BLOLType):
    allowed: tuple[str, ...]

    def describe(self) -> str:
        return f"Enum[{', '.join(self.allowed)}]"


@dataclass(frozen=True)
class ListType(BLOLType):
    element: BLOLType

    def is_compatible_with(self, expected: BLOLType) -> bool:
        if isinstance(expected, UnionType):
            return any(self.is_compatible_with(opt) for opt in expected.options)
        if isinstance(expected, ListType):
            if isinstance(self.element, EmptyListElementType):
                return True
            return self.element.is_compatible_with(expected.element)
        return False

    def describe(self) -> str:
        return f"List<{self.element.describe()}>"


@dataclass(frozen=True)
class EmptyListElementType(BLOLType):
    def describe(self) -> str:
        return "Never"


@dataclass(frozen=True)
class RecordType(BLOLType):
    """Structured nested block type."""

    fields: tuple[tuple[str, BLOLType], ...] = ()
    allow_extra: bool = True

    def describe(self) -> str:
        if not self.fields:
            return "Record"
        inner = ", ".join(f"{k}: {v.describe()}" for k, v in self.fields)
        return f"Record{{{inner}}}"


@dataclass(frozen=True)
class RefType(BLOLType):
    """Typed resource reference (material, concept, learner, session, assessment)."""

    kind: str

    def describe(self) -> str:
        return f"{self.kind.capitalize()}Ref"


@dataclass(frozen=True)
class ArtifactType(BLOLType):
    """Concrete educational artifact produced by an operation."""

    name: str

    def describe(self) -> str:
        return self.name


@dataclass(frozen=True)
class AnyArtifactType(BLOLType):
    def describe(self) -> str:
        return "AnyArtifact"


@dataclass(frozen=True)
class ArtifactHandleType(BLOLType):
    """Handle/reference to a persisted artifact — strictly distinct from ArtifactType."""

    target_name: str = "AnyArtifact"

    def is_compatible_with(self, expected: BLOLType) -> bool:
        if isinstance(expected, UnionType):
            return any(self.is_compatible_with(opt) for opt in expected.options)
        if isinstance(expected, ArtifactHandleType):
            if expected.target_name == "AnyArtifact" or self.target_name == "AnyArtifact":
                return True
            return self.target_name == expected.target_name
        return False

    def describe(self) -> str:
        return f"ArtifactHandle<{self.target_name}>"


@dataclass(frozen=True)
class UnionType(BLOLType):
    options: tuple[BLOLType, ...]

    def describe(self) -> str:
        return " | ".join(opt.describe() for opt in self.options)


# Canonical singleton type instances
STRING_TYPE = PrimitiveType("String")
INT_TYPE = PrimitiveType("Int")
FLOAT_TYPE = PrimitiveType("Float")
BOOL_TYPE = PrimitiveType("Bool")
INT_RANGE_TYPE = RangeType("Int")

MATERIAL_REF_TYPE = RefType("material")
CONCEPT_REF_TYPE = RefType("concept")
LEARNER_REF_TYPE = RefType("learner")
SESSION_REF_TYPE = RefType("session")
ASSESSMENT_REF_TYPE = RefType("assessment")

ANY_ARTIFACT_TYPE = AnyArtifactType()
EXPLANATION_ARTIFACT = ArtifactType("ExplanationArtifact")
DEFINITION_ARTIFACT = ArtifactType("DefinitionArtifact")
DERIVATION_ARTIFACT = ArtifactType("DerivationArtifact")
SOLUTION_ARTIFACT = ArtifactType("SolutionArtifact")
COMPARISON_ARTIFACT = ArtifactType("ComparisonArtifact")
SUMMARY_ARTIFACT = ArtifactType("SummaryArtifact")
QUIZ_ARTIFACT = ArtifactType("QuizArtifact")
ASSESSMENT_ARTIFACT = ArtifactType("AssessmentArtifact")
EVALUATION_ARTIFACT = ArtifactType("EvaluationArtifact")
REVISION_ARTIFACT = ArtifactType("RevisionArtifact")
PLAN_ARTIFACT = ArtifactType("PlanArtifact")
VISUAL_ARTIFACT = ArtifactType("VisualArtifact")


def make_handle(artifact_type: ArtifactType | str = "AnyArtifact") -> ArtifactHandleType:
    name = artifact_type.name if isinstance(artifact_type, ArtifactType) else artifact_type
    return ArtifactHandleType(name)


def union_of(*types: BLOLType) -> UnionType:
    return UnionType(tuple(types))


def list_of(element: BLOLType) -> ListType:
    return ListType(element)


def enum_of(values: Sequence[str]) -> EnumType:
    return EnumType(tuple(values))
