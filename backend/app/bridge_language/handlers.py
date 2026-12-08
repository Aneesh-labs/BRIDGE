"""Controlled vertical-slice operation handlers (EXPLAIN, DEFINE, QUIZ) and OutputValidator."""

from __future__ import annotations

import time
from typing import Any, Type, TypeVar

from pydantic import ValidationError

from .errors import OutputValidationError, ProviderError, StorageError, TypeMismatchError
from .models import (
    BaseArtifact,
    DefinitionArtifact,
    ExplanationArtifact,
    ModelInvocation,
    QuizArtifact,
    SourceContext,
    SourceReference,
)
from .planner import ExecutionContext, PlannedStep
from .providers import AIProvider
from .registry import OperationRegistry
from .storage import StorageBackend

TArtifact = TypeVar("TArtifact", bound=BaseArtifact)


class OutputValidator:
    """Validates provider outputs against declared Pydantic artifact schemas."""

    @staticmethod
    def validate(
        payload: dict[str, Any],
        schema_cls: Type[TArtifact],
        *,
        operation: str,
        metadata: dict[str, Any],
    ) -> TArtifact:
        if not isinstance(payload, dict):
            raise OutputValidationError(
                f"Provider returned non-object payload for {operation}.",
                code="BLOL-V002",
                operation=operation,
            )
        merged = {**payload, **metadata}
        try:
            return schema_cls.model_validate(merged)
        except ValidationError as exc:
            raise OutputValidationError(
                f"Output validation failed for {operation}: {exc.error_count()} schema error(s).",
                code="BLOL-V002",
                operation=operation,
                safe_details={"error_count": exc.error_count()},
            ) from exc


def _resolve_target_label(
    arg: Any,
    bound_artifacts: dict[str, BaseArtifact],
    storage: StorageBackend,
    user_id: str,
    *,
    allowed_artifact_types: tuple[str, ...] | None = None,
    operation: str = "",
) -> tuple[str, SourceReference | None]:
    if isinstance(arg, str):
        return arg, None
    if isinstance(arg, dict) or hasattr(arg, "get"):
        if "$binding" in arg:
            art = bound_artifacts[arg["$binding"]]
            label = getattr(art, "topic", None) or getattr(art, "term", None) or art.artifact_id
            return label, None
        ref_kind = arg.get("ref_kind")
        target = str(arg.get("target", ""))
        if ref_kind == "concept":
            return target, None
        if ref_kind == "artifact":
            art = storage.get_artifact(target, user_id=user_id)
            if allowed_artifact_types is not None and art.artifact_type not in allowed_artifact_types:
                raise TypeMismatchError(
                    f"Operation {operation} cannot accept artifact {target!r} of type {art.artifact_type}.",
                    code="BLOL-T004",
                    operation=operation,
                )
            label = getattr(art, "topic", None) or getattr(art, "term", None) or art.artifact_id
            return label, None
        if ref_kind == "material":
            opts = arg.get("options", {})
            pages = opts.get("pages")
            mat = storage.get_material(target, user_id=user_id)
            excerpt_pages = range(pages[0], pages[1] + 1) if pages else range(1, mat.total_pages + 1)
            if pages and (pages[0] < 1 or pages[1] > mat.total_pages):
                raise StorageError(
                    f"Page range {pages[0]}..{pages[1]} out of bounds for material {target!r} (total pages: {mat.total_pages}).",
                    code="BLOL-R002",
                )
            excerpt = "\n".join(mat.page_texts.get(p, "") for p in excerpt_pages).strip()
            sref = SourceReference(
                material_id=mat.material_id,
                title=mat.title,
                pages=tuple(pages) if pages else None,
                excerpt=excerpt,
            )
            return mat.title, sref
    return str(arg), None


def _build_source_context(
    step: PlannedStep,
    storage: StorageBackend,
    user_id: str,
    extra_refs: list[SourceReference] | None = None,
) -> SourceContext:
    refs: list[SourceReference] = list(extra_refs or ())
    seen_ids: set[str] = {r.material_id for r in refs}
    using_items = step.properties.get("using", ())
    for item in using_items:
        if hasattr(item, "get") and item.get("ref_kind") == "material":
            mat_id = str(item.get("target"))
            opts = item.get("options", {})
            pages = opts.get("pages")
            mat = storage.get_material(mat_id, user_id=user_id)
            if pages and (pages[0] < 1 or pages[1] > mat.total_pages):
                raise StorageError(
                    f"Page range {pages[0]}..{pages[1]} out of bounds for material {mat_id!r} (total pages: {mat.total_pages}).",
                    code="BLOL-R002",
                )
            excerpt_pages = range(pages[0], pages[1] + 1) if pages else range(1, mat.total_pages + 1)
            excerpt = "\n".join(mat.page_texts.get(p, "") for p in excerpt_pages).strip()
            if mat_id not in seen_ids:
                refs.append(
                    SourceReference(
                        material_id=mat.material_id,
                        title=mat.title,
                        pages=tuple(pages) if pages else None,
                        excerpt=excerpt,
                    )
                )
                seen_ids.add(mat_id)
    return SourceContext(user_id=user_id, sources=tuple(refs), untrusted_data_fenced=True)


def _invoke_provider(
    provider: AIProvider,
    *,
    operation: str,
    task_input: dict[str, Any],
    capabilities: tuple[str, ...],
) -> tuple[dict[str, Any], ModelInvocation]:
    start = time.perf_counter()
    try:
        payload, model_id = provider.generate_structured(
            operation=operation,
            task_input=task_input,
            required_capabilities=capabilities,
        )
    except ProviderError:
        raise
    except TimeoutError as exc:
        raise ProviderError(
            f"AI provider timed out during {operation}.",
            code="BLOL-A002",
            operation=operation,
        ) from exc
    except Exception as exc:
        raise ProviderError(
            f"AI provider failed during {operation}.",
            code="BLOL-A001",
            operation=operation,
        ) from exc
    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 3)
    inv = ModelInvocation(
        provider=provider.provider_name,
        model_id=model_id,
        capabilities_used=capabilities,
        latency_ms=elapsed_ms,
        status="success",
    )
    return payload, inv


def explain_handler(
    step: PlannedStep,
    ctx: ExecutionContext,
    task_id: str,
    bound_artifacts: dict[str, BaseArtifact],
    storage: StorageBackend,
    provider: AIProvider,
) -> tuple[ExplanationArtifact, ModelInvocation]:
    topic, primary_ref = _resolve_target_label(
        step.args[0],
        bound_artifacts,
        storage,
        ctx.user_id,
        allowed_artifact_types=("ExplanationArtifact",),
        operation="EXPLAIN",
    )
    extra = [primary_ref] if primary_ref else []
    source_ctx = _build_source_context(step, storage, ctx.user_id, extra_refs=extra)

    task_input = {
        "topic": topic,
        "style": step.properties.get("style", "conceptual"),
        "depth": step.properties.get("depth", "intermediate"),
        "include": list(step.properties.get("include", ())),
        "sources": [s.model_dump() for s in source_ctx.sources],
        "untrusted_data_fenced": source_ctx.untrusted_data_fenced,
    }
    payload, inv = _invoke_provider(
        provider,
        operation="EXPLAIN",
        task_input=task_input,
        capabilities=step.required_capabilities,
    )
    artifact = OutputValidator.validate(
        payload,
        ExplanationArtifact,
        operation="EXPLAIN",
        metadata={
            "owner_user_id": ctx.user_id,
            "session_id": ctx.session_id,
            "task_id": task_id,
            "source_refs": source_ctx.sources,
        },
    )
    return artifact, inv


def define_handler(
    step: PlannedStep,
    ctx: ExecutionContext,
    task_id: str,
    bound_artifacts: dict[str, BaseArtifact],
    storage: StorageBackend,
    provider: AIProvider,
) -> tuple[DefinitionArtifact, ModelInvocation]:
    term, primary_ref = _resolve_target_label(
        step.args[0], bound_artifacts, storage, ctx.user_id
    )
    extra = [primary_ref] if primary_ref else []
    source_ctx = _build_source_context(step, storage, ctx.user_id, extra_refs=extra)

    task_input = {
        "term": term,
        "formal": bool(step.properties.get("formal", False)),
        "sources": [s.model_dump() for s in source_ctx.sources],
        "untrusted_data_fenced": source_ctx.untrusted_data_fenced,
    }
    payload, inv = _invoke_provider(
        provider,
        operation="DEFINE",
        task_input=task_input,
        capabilities=step.required_capabilities,
    )
    artifact = OutputValidator.validate(
        payload,
        DefinitionArtifact,
        operation="DEFINE",
        metadata={
            "owner_user_id": ctx.user_id,
            "session_id": ctx.session_id,
            "task_id": task_id,
            "source_refs": source_ctx.sources,
        },
    )
    return artifact, inv


def quiz_handler(
    step: PlannedStep,
    ctx: ExecutionContext,
    task_id: str,
    bound_artifacts: dict[str, BaseArtifact],
    storage: StorageBackend,
    provider: AIProvider,
) -> tuple[QuizArtifact, ModelInvocation]:
    source_label, primary_ref = _resolve_target_label(
        step.args[0],
        bound_artifacts,
        storage,
        ctx.user_id,
        allowed_artifact_types=("ExplanationArtifact", "SummaryArtifact"),
        operation="QUIZ",
    )
    extra = [primary_ref] if primary_ref else []
    source_ctx = _build_source_context(step, storage, ctx.user_id, extra_refs=extra)

    task_input = {
        "source_label": source_label,
        "count": int(step.properties.get("count", 5)),
        "types": list(step.properties.get("types", ("mcq",))),
        "difficulty": step.properties.get("difficulty", "adaptive"),
        "sources": [s.model_dump() for s in source_ctx.sources],
        "untrusted_data_fenced": source_ctx.untrusted_data_fenced,
    }
    payload, inv = _invoke_provider(
        provider,
        operation="QUIZ",
        task_input=task_input,
        capabilities=step.required_capabilities,
    )
    artifact = OutputValidator.validate(
        payload,
        QuizArtifact,
        operation="QUIZ",
        metadata={
            "owner_user_id": ctx.user_id,
            "session_id": ctx.session_id,
            "task_id": task_id,
            "source_refs": source_ctx.sources,
        },
    )
    return artifact, inv


def register_vertical_slice_handlers(registry: OperationRegistry) -> None:
    """Register the Stage 2 executable handlers (EXPLAIN, DEFINE, QUIZ) onto a registry."""
    registry.register_handler("EXPLAIN", explain_handler)
    registry.register_handler("DEFINE", define_handler)
    registry.register_handler("QUIZ", quiz_handler)
