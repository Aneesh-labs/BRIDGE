"""Immutable ExecutionPlan, ExecutionPlanner, and PermissionChecker."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping

from .ast import TypedProgram, TypedValue
from .errors import (
    CapabilityUnavailableError,
    PermissionDeniedError,
    SemanticError,
)
from .registry import OperationRegistry
from .types import BLOLType


@dataclass(frozen=True)
class PlannedStep:
    """An immutable, inspectable operation step in an ExecutionPlan."""

    step_index: int
    step_id: str
    op_name: str
    op_version: str
    binding_name: str | None
    args: tuple[Any, ...]
    properties: Mapping[str, Any]
    depends_on_steps: tuple[int, ...]
    material_refs: tuple[str, ...]
    artifact_handle_refs: tuple[str, ...]
    output_type: BLOLType
    required_permissions: tuple[str, ...]
    required_capabilities: tuple[str, ...]
    execution_mode: str


@dataclass(frozen=True)
class ExecutionPlan:
    """Immutable, inspectable execution plan compiled from a TypedProgram."""

    plan_id: str
    language_version: str
    source_hash: str
    steps: tuple[PlannedStep, ...]
    required_permissions: frozenset[str]
    required_capabilities: frozenset[str]


@dataclass(frozen=True)
class ExecutionContext:
    """Explicit security, ownership, and capability context for execution."""

    user_id: str
    session_id: str
    permissions: frozenset[str]
    available_capabilities: frozenset[str]
    correlation_id: str = ""
    idempotency_key: str | None = None


def _freeze_value(val: Any) -> Any:
    if isinstance(val, dict):
        return MappingProxyType({k: _freeze_value(v) for k, v in val.items()})
    if isinstance(val, list):
        return tuple(_freeze_value(v) for v in val)
    return val


def _collect_refs(val: Any, material_ids: list[str], artifact_ids: list[str], deps: set[int], binding_to_step: dict[str, int]) -> None:
    if isinstance(val, dict):
        if "$binding" in val:
            bname = val["$binding"]
            if bname in binding_to_step:
                deps.add(binding_to_step[bname])
        elif val.get("ref_kind") == "material":
            material_ids.append(val["target"])
        elif val.get("ref_kind") == "artifact":
            artifact_ids.append(val["target"])
        for sub in val.values():
            _collect_refs(sub, material_ids, artifact_ids, deps, binding_to_step)
    elif isinstance(val, list):
        for item in val:
            _collect_refs(item, material_ids, artifact_ids, deps, binding_to_step)


class ExecutionPlanner:
    """Converts a validated TypedProgram into an immutable ExecutionPlan."""

    def __init__(self, registry: OperationRegistry) -> None:
        self._registry = registry

    def plan(self, typed_program: TypedProgram, *, source: str = "") -> ExecutionPlan:
        if not isinstance(typed_program, TypedProgram):
            raise SemanticError(
                "ExecutionPlanner requires a validated TypedProgram; unvalidated ASTs are rejected.",
                code="BLOL-M012",
            )

        binding_to_step: dict[str, int] = {}
        planned_steps: list[PlannedStep] = []
        all_perms: set[str] = set()
        all_caps: set[str] = set()

        for idx, stmt in enumerate(typed_program.statements):
            op = stmt.operation
            spec = self._registry.get_spec(op.op_name, version=op.op_version)

            deps: set[int] = set()
            material_ids: list[str] = []
            artifact_ids: list[str] = []

            raw_args: list[Any] = []
            for tv in op.args:
                _collect_refs(tv.resolved_value, material_ids, artifact_ids, deps, binding_to_step)
                raw_args.append(_freeze_value(tv.resolved_value))

            raw_props: dict[str, Any] = {}
            for prop_name, prop_spec in spec.property_specs.items():
                if prop_name in op.properties:
                    tv: TypedValue = op.properties[prop_name]
                    _collect_refs(tv.resolved_value, material_ids, artifact_ids, deps, binding_to_step)
                    raw_props[prop_name] = _freeze_value(tv.resolved_value)
                elif prop_spec.default is not None:
                    raw_props[prop_name] = _freeze_value(prop_spec.default)

            step_perms = set(spec.required_permissions)
            if material_ids:
                step_perms.add("material:read")
            if artifact_ids:
                step_perms.add("artifact:read")

            all_perms.update(step_perms)
            all_caps.update(spec.required_capabilities)

            if stmt.binding_name is not None:
                binding_to_step[stmt.binding_name] = idx

            planned_steps.append(
                PlannedStep(
                    step_index=idx,
                    step_id=f"step_{idx}_{op.op_name.lower()}",
                    op_name=op.op_name,
                    op_version=op.op_version,
                    binding_name=stmt.binding_name,
                    args=tuple(raw_args),
                    properties=MappingProxyType(raw_props),
                    depends_on_steps=tuple(sorted(deps)),
                    material_refs=tuple(dict.fromkeys(material_ids)),
                    artifact_handle_refs=tuple(dict.fromkeys(artifact_ids)),
                    output_type=op.output_type,
                    required_permissions=tuple(sorted(step_perms)),
                    required_capabilities=tuple(sorted(spec.required_capabilities)),
                    execution_mode=spec.execution_mode,
                )
            )

        source_hash = hashlib.sha256(source.encode("utf-8")).hexdigest() if source else ""
        return ExecutionPlan(
            plan_id=f"plan_{uuid.uuid4().hex[:12]}",
            language_version=typed_program.version,
            source_hash=source_hash,
            steps=tuple(planned_steps),
            required_permissions=frozenset(all_perms),
            required_capabilities=frozenset(all_caps),
        )


class PermissionChecker:
    """Enforces permissions, capabilities, and handler readiness before execution."""

    def __init__(self, registry: OperationRegistry) -> None:
        self._registry = registry

    def check(self, plan: ExecutionPlan, context: ExecutionContext) -> None:
        for step in plan.steps:
            # Raises UnsupportedOperationError if not implemented / no handler bound
            self._registry.get_handler(step.op_name, version=step.op_version)

        missing_perms = sorted(plan.required_permissions - context.permissions)
        if missing_perms:
            raise PermissionDeniedError(
                f"Missing required permission(s): {', '.join(missing_perms)}.",
                code="BLOL-P001",
                safe_details={"missing_permissions": missing_perms},
            )

        missing_caps = sorted(plan.required_capabilities - context.available_capabilities)
        if missing_caps:
            raise CapabilityUnavailableError(
                f"Missing required capability(ies): {', '.join(missing_caps)}.",
                code="BLOL-C001",
                safe_details={"missing_capabilities": missing_caps},
            )
