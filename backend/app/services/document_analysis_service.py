"""Document-first intelligence service for Notes Analysis, Section Analysis, and Quiz Intelligence."""

from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..bridge_language.errors import ProviderError
from ..bridge_language.models import QuizArtifact
from ..bridge_language.providers import AIProvider
from ..core.config import Settings
from ..core.exceptions import AppException
from ..core.perf import PerformanceTrace
from ..ingestion.doc_intelligence import HierarchicalDocument, SectionNode, build_hierarchical_document
from ..repositories.domain import LearningArtifactRepository, SourceRecordRepository
from ..ulr.schema import ULRDocument
from .context_retrieval import ContextRetrievalService
from .learning_api_service import resolve_ai_provider
from .ulr_query import load_user_ulr_documents


@dataclass(frozen=True)
class AnalysisResult:
    artifact_id: uuid.UUID
    artifact_type: str
    content: dict[str, Any]
    perf: dict[str, Any]


async def _call_provider_async(
    provider: AIProvider,
    *,
    operation: str,
    task_input: dict[str, Any],
    required_capabilities: tuple[str, ...],
    trace: PerformanceTrace,
) -> tuple[dict[str, Any], str]:
    """Call `agenerate_structured` when available, otherwise run `generate_structured` in a thread."""
    t0 = asyncio.get_running_loop().time()
    if hasattr(provider, "agenerate_structured"):
        payload, model_id = await provider.agenerate_structured(  # type: ignore[attr-defined]
            operation=operation,
            task_input=task_input,
            required_capabilities=required_capabilities,
        )
    else:
        payload, model_id = await asyncio.to_thread(
            provider.generate_structured,
            operation=operation,
            task_input=task_input,
            required_capabilities=required_capabilities,
        )

    meta = getattr(provider, "last_metadata", None)
    duration_ms = getattr(meta, "duration_ms", None)
    if duration_ms is None:
        duration_ms = round((asyncio.get_running_loop().time() - t0) * 1000.0, 2)

    trace.record_llm_call(
        duration_ms=float(duration_ms),
        model_id=model_id,
        provider=getattr(provider, "provider_name", None),
        input_tokens=getattr(meta, "input_tokens", None),
        output_tokens=getattr(meta, "output_tokens", None),
        retries=max(0, (getattr(meta, "attempts", 1) or 1) - 1),
        fallback_used=bool(getattr(meta, "fallback_attempted", False)),
    )
    return payload, model_id


def _deduplicate_and_enrich_questions(
    raw_questions: list[dict[str, Any]],
    *,
    default_source_ref: str,
) -> list[dict[str, Any]]:
    """Remove duplicate prompts and ensure required educational metadata fields exist."""
    seen_prompts: set[str] = set()
    cleaned: list[dict[str, Any]] = []
    for idx, q in enumerate(raw_questions, start=1):
        if not isinstance(q, dict):
            continue
        prompt = str(q.get("prompt", "")).strip()
        if not prompt:
            continue
        norm = " ".join(prompt.lower().split())
        if norm in seen_prompts:
            continue
        seen_prompts.add(norm)

        item = dict(q)
        item.setdefault("question_id", f"q_{idx}")
        item.setdefault("question_type", "mcq")
        item.setdefault("category", "conceptual")
        item.setdefault("difficulty", "medium")
        item.setdefault("concept", "Core Concept")
        item.setdefault("source_reference", default_source_ref)
        item.setdefault("options", [])
        item.setdefault("explanation", "")
        cleaned.append(item)
    return cleaned


class DocumentAnalysisService:
    """High-speed, document-first intelligence pipeline with caching and parallel section analysis."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        settings: Settings,
        provider_override: AIProvider | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._provider_override = provider_override
        self._artifacts = LearningArtifactRepository(session)
        self._sources = SourceRecordRepository(session)
        self._retriever = ContextRetrievalService()

    async def _load_source_hdoc(
        self,
        *,
        user_id: uuid.UUID,
        source_id: uuid.UUID,
        trace: PerformanceTrace,
    ) -> tuple[ULRDocument, HierarchicalDocument]:
        with trace.measure("db"):
            await self._sources.get_by_id_and_owner(source_id, user_id=user_id)
            ulr_by_source = await load_user_ulr_documents(self._session, user_id=user_id, limit=100)

        pair = ulr_by_source.get(str(source_id))
        if pair is None:
            raise AppException(
                "ULR representation has not been generated for this material yet.",
                error_code="ULR_NOT_FOUND",
                status_code=404,
            )
        ulr_doc = pair[1]
        with trace.measure("section_detection"):
            hdoc = build_hierarchical_document(ulr_doc)
        return ulr_doc, hdoc

    async def _find_cached_artifact(
        self,
        *,
        user_id: uuid.UUID,
        artifact_type: str,
        cache_key: str,
        trace: PerformanceTrace,
    ) -> Any | None:
        with trace.measure("db"):
            arts = await self._artifacts.list_by_owner(user_id=user_id, limit=50)
        for art in arts:
            if getattr(art, "artifact_type", None) != artifact_type:
                continue
            content = getattr(art, "content", None)
            if isinstance(content, dict) and content.get("_cache_key") == cache_key:
                return art
        return None

    async def analyze_notes(
        self,
        *,
        user_id: uuid.UUID,
        source_id: uuid.UUID,
        request_id: str | None = None,
    ) -> AnalysisResult:
        trace = PerformanceTrace(operation="analyze_notes", request_id=request_id)
        _ulr_doc, hdoc = await self._load_source_hdoc(user_id=user_id, source_id=source_id, trace=trace)
        cache_key = f"notes:{source_id}:{hdoc.content_hash}"

        cached = await self._find_cached_artifact(
            user_id=user_id,
            artifact_type="NotesAnalysis",
            cache_key=cache_key,
            trace=trace,
        )
        if cached is not None:
            trace.cache_hit = True
            trace.finish(len(json.dumps(cached.content)))
            trace.log_summary()
            return AnalysisResult(
                artifact_id=cached.id,
                artifact_type="NotesAnalysis",
                content=cached.content,
                perf=trace.to_dict(),
            )

        provider = resolve_ai_provider(self._settings, self._provider_override)
        doc_context = hdoc.to_shared_context_dict(max_sections=12, max_chars_per_section=1200)

        try:
            payload, model_id = await _call_provider_async(
                provider,
                operation="ANALYZE_NOTES",
                task_input={
                    "filename": hdoc.filename,
                    "document_context": doc_context,
                },
                required_capabilities=("reasoning", "structured_json"),
                trace=trace,
            )
        except ProviderError as exc:
            raise AppException(str(exc), error_code=exc.code or "AI_PROVIDER_ERROR", status_code=502) from exc

        with trace.measure("validation"):
            normalized: dict[str, Any] = {
                "_cache_key": cache_key,
                "source_id": str(source_id),
                "filename": hdoc.filename,
                "model_used": model_id,
                "title": payload.get("title") or hdoc.filename,
                "central_idea": payload.get("central_idea") or "",
                "definitions": payload.get("definitions") or [],
                "terminology": payload.get("terminology") or [],
                "principles_and_laws": payload.get("principles_and_laws") or [],
                "equations": payload.get("equations") or list(hdoc.all_equations[:20]),
                "derivations": payload.get("derivations") or [],
                "examples": payload.get("examples") or [],
                "important_facts": payload.get("important_facts") or [],
                "concept_relationships": payload.get("concept_relationships") or [],
                "common_misconceptions": payload.get("common_misconceptions") or [],
                "exam_points": payload.get("exam_points") or [],
                "supplementary_notes": payload.get("supplementary_notes") or [],
            }

        with trace.measure("db"):
            saved = await self._artifacts.create(
                user_id=user_id,
                artifact_type="NotesAnalysis",
                content=normalized,
                source_references=[{"source_id": str(source_id), "filename": hdoc.filename}],
            )

        trace.finish(len(json.dumps(normalized)))
        trace.log_summary()
        return AnalysisResult(
            artifact_id=saved.id,
            artifact_type="NotesAnalysis",
            content=normalized,
            perf=trace.to_dict(),
        )

    async def analyze_sections(
        self,
        *,
        user_id: uuid.UUID,
        source_id: uuid.UUID,
        section_ids: list[str] | None = None,
        max_sections: int = 6,
        request_id: str | None = None,
    ) -> AnalysisResult:
        trace = PerformanceTrace(operation="analyze_sections", request_id=request_id)
        _ulr_doc, hdoc = await self._load_source_hdoc(user_id=user_id, source_id=source_id, trace=trace)

        target_sections: list[SectionNode] = list(hdoc.sections)
        if section_ids:
            wanted = set(section_ids)
            target_sections = [s for s in target_sections if s.section_id in wanted]
        target_sections = target_sections[: max(1, min(max_sections, 12))]
        if not target_sections:
            raise AppException("No matching sections found.", error_code="RESOURCE_NOT_FOUND", status_code=404)

        sec_key = ",".join(s.section_id for s in target_sections)
        cache_key = f"sections:{source_id}:{hdoc.content_hash}:{sec_key}"

        cached = await self._find_cached_artifact(
            user_id=user_id,
            artifact_type="SectionAnalysis",
            cache_key=cache_key,
            trace=trace,
        )
        if cached is not None:
            trace.cache_hit = True
            trace.finish(len(json.dumps(cached.content)))
            trace.log_summary()
            return AnalysisResult(
                artifact_id=cached.id,
                artifact_type="SectionAnalysis",
                content=cached.content,
                perf=trace.to_dict(),
            )

        provider = resolve_ai_provider(self._settings, self._provider_override)
        semaphore = asyncio.Semaphore(4)

        async def _analyze_one(sec: SectionNode) -> dict[str, Any]:
            async with semaphore:
                payload, model_id = await _call_provider_async(
                    provider,
                    operation="ANALYZE_SECTION",
                    task_input={
                        "section": sec.to_prompt_dict(max_body_chars=3500),
                        "document_outline": list(hdoc.outline),
                        "key_equations": list(sec.equations or hdoc.all_equations[:10]),
                    },
                    required_capabilities=("reasoning", "structured_json"),
                    trace=trace,
                )
                return {
                    "section_id": sec.section_id,
                    "title": payload.get("title") or sec.title,
                    "source_location": payload.get("source_location")
                    or f"{hdoc.filename} (pp. {sec.page_start or 1}-{sec.page_end or sec.page_start or 1})",
                    "core_objective": payload.get("core_objective") or "",
                    "key_concepts": payload.get("key_concepts") or [],
                    "detailed_explanation": payload.get("detailed_explanation") or "",
                    "logical_structure": payload.get("logical_structure") or [],
                    "important_relationships": payload.get("important_relationships") or [],
                    "equations_and_examples": payload.get("equations_and_examples") or [],
                    "prerequisites": payload.get("prerequisites") or [],
                    "connections_to_other_sections": payload.get("connections_to_other_sections") or [],
                    "potential_misunderstandings": payload.get("potential_misunderstandings") or [],
                    "understanding_questions": payload.get("understanding_questions") or [],
                    "model_used": model_id,
                }

        try:
            analyzed = await asyncio.gather(*(_analyze_one(s) for s in target_sections))
        except ProviderError as exc:
            raise AppException(str(exc), error_code=exc.code or "AI_PROVIDER_ERROR", status_code=502) from exc

        content: dict[str, Any] = {
            "_cache_key": cache_key,
            "source_id": str(source_id),
            "filename": hdoc.filename,
            "section_count": len(analyzed),
            "sections": list(analyzed),
        }
        with trace.measure("db"):
            saved = await self._artifacts.create(
                user_id=user_id,
                artifact_type="SectionAnalysis",
                content=content,
                source_references=[{"source_id": str(source_id), "filename": hdoc.filename}],
            )

        trace.finish(len(json.dumps(content)))
        trace.log_summary()
        return AnalysisResult(
            artifact_id=saved.id,
            artifact_type="SectionAnalysis",
            content=content,
            perf=trace.to_dict(),
        )

    async def generate_grounded_quiz(
        self,
        *,
        user_id: uuid.UUID,
        topic: str,
        count: int = 3,
        difficulty: str = "medium",
        source_ids: list[uuid.UUID] | None = None,
        request_id: str | None = None,
    ) -> tuple[uuid.UUID, QuizArtifact, dict[str, Any]]:
        trace = PerformanceTrace(operation="generate_quiz", request_id=request_id)
        provider = resolve_ai_provider(self._settings, self._provider_override)

        with trace.measure("db"):
            ulr_by_source = await load_user_ulr_documents(self._session, user_id=user_id, limit=50)

        selected = {str(s) for s in source_ids} if source_ids else None
        ulr_docs: list[tuple[uuid.UUID, ULRDocument]] = []
        source_refs: list[dict[str, Any]] = []
        equations: list[str] = []
        outline: list[str] = []

        for sid, (_art, doc) in ulr_by_source.items():
            if selected is not None and sid not in selected:
                continue
            ulr_docs.append((user_id, doc))
            hdoc = build_hierarchical_document(doc)
            outline.extend(hdoc.outline[:10])
            equations.extend(hdoc.all_equations[:10])
            source_refs.append({"source_id": sid, "filename": hdoc.filename})

        if selected is not None and not ulr_docs:
            raise AppException(
                "No matching uploaded materials found for this user.",
                error_code="RESOURCE_NOT_FOUND",
                status_code=404,
            )

        with trace.measure("retrieval"):
            retrieved = self._retriever.retrieve(
                user_id=user_id,
                query=topic,
                ulr_docs=ulr_docs,
                max_chars=12000,
                max_items=25,
            )

        diff_map = {"beginner": "easy", "intermediate": "medium", "advanced": "hard"}
        norm_diff = diff_map.get(difficulty, difficulty)
        sources_payload = [
            {
                "filename": item.filename,
                "page": item.page_number,
                "kind": item.kind,
                "text": item.text,
            }
            for item in retrieved.items
        ]

        try:
            payload, model_id = await _call_provider_async(
                provider,
                operation="QUIZ",
                task_input={
                    "source_label": topic,
                    "count": count,
                    "difficulty": norm_diff,
                    "types": ["mcq", "true_false", "numerical"],
                    "outline": outline[:15],
                    "equations": equations[:15],
                    "sources": sources_payload,
                },
                required_capabilities=("reasoning", "structured_json"),
                trace=trace,
            )
        except ProviderError as exc:
            raise AppException(str(exc), error_code=exc.code or "AI_PROVIDER_ERROR", status_code=502) from exc

        with trace.measure("validation"):
            default_ref = source_refs[0]["filename"] if source_refs else topic
            cleaned_questions = _deduplicate_and_enrich_questions(
                list(payload.get("questions") or []),
                default_source_ref=default_ref,
            )[:count]

            quiz_artifact = QuizArtifact.model_validate(
                {
                    "artifact_id": f"quiz_{uuid.uuid4().hex[:12]}",
                    "owner_user_id": str(user_id),
                    "session_id": f"sess_{uuid.uuid4().hex[:12]}",
                    "task_id": f"task_{uuid.uuid4().hex[:12]}",
                    "source_label": str(payload.get("source_label") or topic),
                    "difficulty": norm_diff,
                    "questions": cleaned_questions,
                    "generated_by": model_id,
                }
            )
            full_content = quiz_artifact.model_dump(mode="json")
            # Preserve enriched per-question metadata (source_reference, concept, category) alongside QuizArtifact
            for idx, q_meta in enumerate(cleaned_questions):
                if idx < len(full_content["questions"]):
                    full_content["questions"][idx]["source_reference"] = q_meta.get("source_reference", default_ref)
                    full_content["questions"][idx]["concept"] = q_meta.get("concept", "Core Concept")
                    full_content["questions"][idx]["category"] = q_meta.get("category", "conceptual")

        with trace.measure("db"):
            saved = await self._artifacts.create(
                user_id=user_id,
                artifact_type="QuizArtifact",
                content=full_content,
                source_references=source_refs,
            )

        trace.finish(len(json.dumps(full_content)))
        trace.log_summary()
        return saved.id, quiz_artifact, trace.to_dict()
