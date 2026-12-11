"""BLOL semantic validator and static type resolver."""

from __future__ import annotations

from typing import Any

from .ast import (
    BindingStmtNode,
    BlockNode,
    IdentNode,
    ListNode,
    LiteralNode,
    OperationNode,
    ProgramNode,
    RangeNode,
    RefNode,
    TypedOperation,
    TypedProgram,
    TypedStatement,
    TypedValue,
    ValueNode,
)
from .errors import (
    InvalidPropertyError,
    MissingArgumentError,
    SemanticError,
    TypeMismatchError,
    UnknownIdentifierError,
)
from .registry import OperationRegistry, OperationSpec
from .types import (
    ASSESSMENT_REF_TYPE,
    BOOL_TYPE,
    CONCEPT_REF_TYPE,
    FLOAT_TYPE,
    INT_RANGE_TYPE,
    INT_TYPE,
    LEARNER_REF_TYPE,
    MATERIAL_REF_TYPE,
    SESSION_REF_TYPE,
    STRING_TYPE,
    BLOLType,
    EmptyListElementType,
    EnumType,
    ListType,
    RecordType,
    UnionType,
    make_handle,
)

VALID_REF_KINDS: dict[str, BLOLType] = {
    "material": MATERIAL_REF_TYPE,
    "concept": CONCEPT_REF_TYPE,
    "learner": LEARNER_REF_TYPE,
    "session": SESSION_REF_TYPE,
    "assessment": ASSESSMENT_REF_TYPE,
    "artifact": make_handle("AnyArtifact"),
}

VALID_REF_OPTIONS: dict[str, dict[str, BLOLType]] = {
    "material": {"pages": INT_RANGE_TYPE, "section": STRING_TYPE},
    "concept": {},
    "learner": {},
    "session": {},
    "assessment": {},
    "artifact": {},
}


def _accepts_enum(expected: BLOLType | None) -> EnumType | None:
    if isinstance(expected, EnumType):
        return expected
    if isinstance(expected, ListType):
        return _accepts_enum(expected.element)
    if isinstance(expected, UnionType):
        for opt in expected.options:
            found = _accepts_enum(opt)
            if found is not None:
                return found
    return None


class SemanticValidator:
    """Performs static semantic validation and type resolution on a ProgramNode AST."""

    def __init__(self, registry: OperationRegistry) -> None:
        self._registry = registry

    def validate(self, program: ProgramNode) -> TypedProgram:
        bindings: dict[str, BLOLType] = {}
        typed_statements: list[TypedStatement] = []

        for stmt in program.statements:
            op_node = stmt.operation
            typed_op = self._validate_operation(op_node, bindings)

            binding_name: str | None = None
            if isinstance(stmt, BindingStmtNode):
                binding_name = stmt.name
                if binding_name in bindings:
                    raise SemanticError(
                        f"Duplicate binding identifier {binding_name!r}. Bindings are immutable in BLOL.",
                        code="BLOL-M006",
                        span=stmt.span,
                        field=binding_name,
                    )
                bindings[binding_name] = typed_op.output_type

            typed_statements.append(
                TypedStatement(
                    binding_name=binding_name,
                    operation=typed_op,
                    span=stmt.span,
                )
            )

        return TypedProgram(
            version=program.version,
            statements=tuple(typed_statements),
            bindings=dict(bindings),
            span=program.span,
        )

    def _validate_operation(
        self,
        op_node: OperationNode,
        bindings: dict[str, BLOLType],
    ) -> TypedOperation:
        spec: OperationSpec = self._registry.get_spec(op_node.op_name)

        # 1. Validate positional argument count
        required_count = sum(1 for a in spec.arg_specs if a.required)
        max_count = len(spec.arg_specs)
        if len(op_node.args) < required_count:
            missing = spec.arg_specs[len(op_node.args)].name
            raise MissingArgumentError(
                f"Operation {spec.op_id} requires argument {missing!r}.",
                code="BLOL-M003",
                span=op_node.span,
                operation=spec.op_id,
                field=missing,
            )
        if len(op_node.args) > max_count:
            raise SemanticError(
                f"Operation {spec.op_id} accepts at most {max_count} positional argument(s), got {len(op_node.args)}.",
                code="BLOL-M008",
                span=op_node.span,
                operation=spec.op_id,
            )

        # 2. Type-check positional arguments
        typed_args: list[TypedValue] = []
        for idx, arg_node in enumerate(op_node.args):
            arg_spec = spec.arg_specs[idx]
            typed_val = self._resolve_value(
                arg_node,
                bindings,
                expected=arg_spec.blol_type,
                op_id=spec.op_id,
                field_name=arg_spec.name,
                is_arg_position=True,
            )
            if not typed_val.blol_type.is_compatible_with(arg_spec.blol_type):
                raise TypeMismatchError(
                    f"Argument {arg_spec.name!r} of {spec.op_id} expected {arg_spec.blol_type.describe()}, got {typed_val.blol_type.describe()}.",
                    code="BLOL-T001",
                    span=arg_node.span,
                    operation=spec.op_id,
                    field=arg_spec.name,
                )
            if arg_spec.min_length is not None and isinstance(typed_val.resolved_value, list):
                if len(typed_val.resolved_value) < arg_spec.min_length:
                    raise SemanticError(
                        f"Argument {arg_spec.name!r} of {spec.op_id} requires at least {arg_spec.min_length} item(s).",
                        code="BLOL-M009",
                        span=arg_node.span,
                        operation=spec.op_id,
                        field=arg_spec.name,
                    )
            typed_args.append(typed_val)

        # 3. Validate properties
        raw_props = op_node.properties_dict()
        for prop_name, prop_node in raw_props.items():
            if prop_name not in spec.property_specs:
                raise InvalidPropertyError(
                    f"Unknown property {prop_name!r} for operation {spec.op_id}.",
                    code="BLOL-M004",
                    span=prop_node.span,
                    operation=spec.op_id,
                    field=prop_name,
                )

        typed_props: dict[str, TypedValue] = {}
        for prop_name, prop_spec in spec.property_specs.items():
            if prop_name not in raw_props:
                if prop_spec.required:
                    raise MissingArgumentError(
                        f"Operation {spec.op_id} requires property {prop_name!r}.",
                        code="BLOL-M003",
                        span=op_node.span,
                        operation=spec.op_id,
                        field=prop_name,
                    )
                continue

            prop_node = raw_props[prop_name]
            typed_val = self._resolve_value(
                prop_node,
                bindings,
                expected=prop_spec.blol_type,
                op_id=spec.op_id,
                field_name=prop_name,
                is_arg_position=False,
            )
            if not typed_val.blol_type.is_compatible_with(prop_spec.blol_type):
                raise TypeMismatchError(
                    f"Property {prop_name!r} of {spec.op_id} expected {prop_spec.blol_type.describe()}, got {typed_val.blol_type.describe()}.",
                    code="BLOL-T001",
                    span=prop_node.span,
                    operation=spec.op_id,
                    field=prop_name,
                )
            self._check_constraints(typed_val, prop_spec, spec.op_id)
            typed_props[prop_name] = typed_val

        return TypedOperation(
            op_name=spec.op_id,
            op_version=spec.version,
            args=tuple(typed_args),
            properties=typed_props,
            output_type=spec.output_type,
            span=op_node.span,
        )

    def _check_constraints(self, typed_val: TypedValue, prop_spec: Any, op_id: str) -> None:
        val = typed_val.resolved_value
        if prop_spec.min_value is not None and isinstance(val, (int, float)):
            if val < prop_spec.min_value:
                raise TypeMismatchError(
                    f"Property {prop_spec.name!r} of {op_id} must be >= {prop_spec.min_value}, got {val}.",
                    code="BLOL-T002",
                    span=typed_val.node.span,
                    operation=op_id,
                    field=prop_spec.name,
                )
        if prop_spec.max_value is not None and isinstance(val, (int, float)):
            if val > prop_spec.max_value:
                raise TypeMismatchError(
                    f"Property {prop_spec.name!r} of {op_id} must be <= {prop_spec.max_value}, got {val}.",
                    code="BLOL-T002",
                    span=typed_val.node.span,
                    operation=op_id,
                    field=prop_spec.name,
                )
        if prop_spec.min_length is not None and isinstance(val, list):
            if len(val) < prop_spec.min_length:
                raise SemanticError(
                    f"Property {prop_spec.name!r} of {op_id} requires at least {prop_spec.min_length} item(s).",
                    code="BLOL-M009",
                    span=typed_val.node.span,
                    operation=op_id,
                    field=prop_spec.name,
                )

    def _resolve_value(
        self,
        node: ValueNode,
        bindings: dict[str, BLOLType],
        *,
        expected: BLOLType | None,
        op_id: str,
        field_name: str,
        is_arg_position: bool,
    ) -> TypedValue:
        if isinstance(node, LiteralNode):
            t = {
                "string": STRING_TYPE,
                "int": INT_TYPE,
                "float": FLOAT_TYPE,
                "bool": BOOL_TYPE,
            }[node.kind]
            return TypedValue(node=node, blol_type=t, resolved_value=node.value)

        if isinstance(node, RangeNode):
            if node.start > node.end:
                raise SemanticError(
                    f"Invalid range {node.start}..{node.end}: start must be <= end.",
                    code="BLOL-M007",
                    span=node.span,
                    operation=op_id,
                    field=field_name,
                )
            return TypedValue(
                node=node,
                blol_type=INT_RANGE_TYPE,
                resolved_value=(node.start, node.end),
            )

        if isinstance(node, IdentNode):
            if node.name in bindings:
                return TypedValue(
                    node=node,
                    blol_type=bindings[node.name],
                    resolved_value={"$binding": node.name},
                    referenced_binding=node.name,
                )
            if not is_arg_position:
                enum_t = _accepts_enum(expected)
                if enum_t is not None:
                    if node.name not in enum_t.allowed:
                        raise TypeMismatchError(
                            f"Invalid enum value {node.name!r} for {field_name!r}. Allowed: {', '.join(enum_t.allowed)}.",
                            code="BLOL-T003",
                            span=node.span,
                            operation=op_id,
                            field=field_name,
                        )
                    return TypedValue(node=node, blol_type=enum_t, resolved_value=node.name)
            raise UnknownIdentifierError(
                f"Undefined identifier {node.name!r}.",
                code="BLOL-M002",
                span=node.span,
                operation=op_id,
                field=field_name,
                hint="Declare bindings with `let` before referencing them, or quote string values.",
            )

        if isinstance(node, RefNode):
            if node.kind not in VALID_REF_KINDS:
                raise SemanticError(
                    f"Unknown reference constructor {node.kind!r}.",
                    code="BLOL-M010",
                    span=node.span,
                    operation=op_id,
                    field=field_name,
                )
            if node.kind in ("learner", "session") and node.is_symbolic_target and node.target != "current":
                raise SemanticError(
                    f"Symbolic {node.kind} target must be `current`, got {node.target!r}.",
                    code="BLOL-M011",
                    span=node.span,
                    operation=op_id,
                    field=field_name,
                )
            if node.kind not in ("learner", "session") and node.is_symbolic_target:
                raise SemanticError(
                    f"Reference {node.kind}(...) requires a string ID, got symbolic identifier {node.target!r}.",
                    code="BLOL-M011",
                    span=node.span,
                    operation=op_id,
                    field=field_name,
                )
            allowed_opts = VALID_REF_OPTIONS[node.kind]
            resolved_opts: dict[str, Any] = {}
            for opt_key, opt_val in node.options:
                if opt_key not in allowed_opts:
                    raise InvalidPropertyError(
                        f"Unknown option {opt_key!r} for {node.kind}(...) reference.",
                        code="BLOL-M004",
                        span=opt_val.span,
                        operation=op_id,
                        field=f"{node.kind}.{opt_key}",
                    )
                expected_opt_type = allowed_opts[opt_key]
                tv = self._resolve_value(
                    opt_val,
                    bindings,
                    expected=expected_opt_type,
                    op_id=op_id,
                    field_name=f"{field_name}.{opt_key}",
                    is_arg_position=False,
                )
                if not tv.blol_type.is_compatible_with(expected_opt_type):
                    raise TypeMismatchError(
                        f"{node.kind}(..., {opt_key}: ...) expects {expected_opt_type.describe()}, got {tv.blol_type.describe()}.",
                        code="BLOL-T001",
                        span=opt_val.span,
                        operation=op_id,
                        field=opt_key,
                    )
                resolved_opts[opt_key] = tv.resolved_value
            return TypedValue(
                node=node,
                blol_type=VALID_REF_KINDS[node.kind],
                resolved_value={
                    "ref_kind": node.kind,
                    "target": node.target,
                    "options": resolved_opts,
                },
            )

        if isinstance(node, ListNode):
            if not node.elements:
                return TypedValue(
                    node=node,
                    blol_type=ListType(EmptyListElementType()),
                    resolved_value=[],
                )
            elem_expected = expected.element if isinstance(expected, ListType) else None
            resolved_elems: list[Any] = []
            elem_types: list[BLOLType] = []
            for el in node.elements:
                tv = self._resolve_value(
                    el,
                    bindings,
                    expected=elem_expected,
                    op_id=op_id,
                    field_name=field_name,
                    is_arg_position=is_arg_position,
                )
                resolved_elems.append(tv.resolved_value)
                elem_types.append(tv.blol_type)
            unified_elem = elem_types[0] if all(t == elem_types[0] for t in elem_types) else UnionType(tuple(dict.fromkeys(elem_types)))
            return TypedValue(
                node=node,
                blol_type=ListType(unified_elem),
                resolved_value=resolved_elems,
            )

        if isinstance(node, BlockNode):
            resolved_map: dict[str, Any] = {}
            for k, v in node.properties:
                tv = self._resolve_value(
                    v,
                    bindings,
                    expected=None,
                    op_id=op_id,
                    field_name=f"{field_name}.{k}",
                    is_arg_position=False,
                )
                resolved_map[k] = tv.resolved_value
            return TypedValue(node=node, blol_type=RecordType(), resolved_value=resolved_map)

        raise SemanticError(f"Unsupported AST node: {type(node).__name__}", code="BLOL-M001")
