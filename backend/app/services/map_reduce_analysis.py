"""Complete document-coverage Map-Reduce engine for durable chapter analysis."""

from __future__ import annotations

import asyncio
import hashlib
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..bridge_language.errors import ProviderError
from ..bridge_language.providers import AIProvider
from ..core.config import Settings
from ..core.perf import PerformanceTrace
from ..ingestion.doc_intelligence import HierarchicalDocument, SectionNode, build_hierarchical_document
from ..repositories.domain import LearningArtifactRepository, SourceRecordRepository
from ..repositories.jobs import AnalysisJobRepository
from ..storage.exceptions import StorageError
from ..storage.postgres import PostgresBlobStorageProvider
from .learning_api_service import resolve_ai_provider
from .ulr_query import load_user_ulr_documents

PIPELINE_VERSION = "3.0.0"
PROMPT_VERSION = "2.0.0"
SCHEMA_VERSION = "1.0.0"


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def build_coverage_manifest(hdoc: HierarchicalDocument) -> dict[str, Any]:
    """Build a section-level coverage manifest across ALL sections (no silent cap)."""
    sections: list[dict[str, Any]] = []
    for sec in hdoc.sections:
        sections.append(
            {
                "section_id": sec.section_id,
                "title": sec.title,
                "section_path": list(sec.section_path),
                "page_start": sec.page_start,
                "page_end": sec.page_end,
                "char_count": sec.char_count,
                "content_hash": _hash_text(sec.body_text),
                "processing_status": "empty" if not sec.body_text.strip() else "pending",
            }
        )
    return {
        "document_id": hdoc.source_id,
        "filename": hdoc.filename,
        "content_hash": hdoc.content_hash,
        "total_sections": len(sections),
        "processed_sections": 0,
        "failed_sections": 0,
        "empty_sections": sum(1 for s in sections if s["processing_status"] == "empty"),
        "coverage_status": "pending",
        "sections": sections,
    }


def _split_oversized_paragraph(paragraph: str, max_chars: int) -> list[str]:
    """Split a single paragraph larger than `max_chars` without dropping any characters."""
    if len(paragraph) <= max_chars:
        return [paragraph]
    parts: list[str] = []
    start = 0
    while start < len(paragraph):
        end = min(len(paragraph), start + max_chars)
        if end < len(paragraph):
            # Prefer splitting on sentence or space boundary
            split_at = max(paragraph.rfind(". ", start, end), paragraph.rfind(" ", start, end))
            if split_at > start + max_chars // 2:
                end = split_at + 1
        parts.append(paragraph[start:end].strip())
        start = end
    return [p for p in parts if p]


def split_section_for_budget(section: SectionNode, *, max_chars: int = 5500) -> list[dict[str, Any]]:
    """Split oversized sections cleanly along paragraph (or sentence) boundaries without breaking formulas."""
    text = section.body_text.strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [
            {
                **section.to_prompt_dict(max_body_chars=max_chars),
                "chunk_index": 1,
                "total_chunks": 1,
            }
        ]

    chunks: list[dict[str, Any]] = []
    raw_paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    paragraphs: list[str] = []
    for p in raw_paragraphs:
        paragraphs.extend(_split_oversized_paragraph(p, max_chars))

    buf: list[str] = []
    buf_len = 0
    for p in paragraphs:
        if buf and buf_len + len(p) + 2 > max_chars:
            chunks.append(
                {
                    "section_id": f"{section.section_id}_p{len(chunks) + 1}",
                    "title": f"{section.title} (Part {len(chunks) + 1})",
                    "level": section.level,
                    "page_start": section.page_start,
                    "page_end": section.page_end,
                    "section_path": list(section.section_path),
                    "equations": list(section.equations) if not chunks else [],
                    "definitions": list(section.definitions) if not chunks else [],
                    "segment_ids": list(section.segment_ids),
                    "body_text": "\n\n".join(buf),
                }
            )
            buf = [p]
            buf_len = len(p)
        else:
            buf.append(p)
            buf_len += len(p) + 2

    if buf:
        part_num = len(chunks) + 1
        chunks.append(
            {
                "section_id": f"{section.section_id}_p{part_num}" if part_num > 1 else section.section_id,
                "title": f"{section.title} (Part {part_num})" if part_num > 1 else section.title,
                "level": section.level,
                "page_start": section.page_start,
                "page_end": section.page_end,
                "section_path": list(section.section_path),
                "equations": list(section.equations) if not chunks else [],
                "definitions": list(section.definitions) if not chunks else [],
                "segment_ids": list(section.segment_ids),
                "body_text": "\n\n".join(buf),
            }
        )

    total = len(chunks)
    for idx, ch in enumerate(chunks, start=1):
        ch["chunk_index"] = idx
        ch["total_chunks"] = total
    return chunks


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4) if text else 0


def group_chunks_into_batches(
    sections: tuple[SectionNode, ...],
    *,
    max_batch_chars: int = 18000,
    max_section_chars: int = 5500,
    max_batch_tokens: int = 4500,
) -> list[list[dict[str, Any]]]:
    """Group all section chunks into token-budgeted batches covering 100% of sections."""
    all_chunks: list[dict[str, Any]] = []
    for sec in sections:
        all_chunks.extend(split_section_for_budget(sec, max_chars=max_section_chars))

    if not all_chunks:
        return []

    batches: list[list[dict[str, Any]]] = []
    cur_batch: list[dict[str, Any]] = []
    cur_len = 0
    cur_tokens = 0
    for ch in all_chunks:
        body = str(ch.get("body_text") or "")
        ch_len = len(body)
        ch_tokens = estimate_tokens(body)
        if cur_batch and (cur_len + ch_len > max_batch_chars or cur_tokens + ch_tokens > max_batch_tokens):
            batches.append(cur_batch)
            cur_batch = [ch]
            cur_len = ch_len
            cur_tokens = ch_tokens
        else:
            cur_batch.append(ch)
            cur_len += ch_len
            cur_tokens += ch_tokens
    if cur_batch:
        batches.append(cur_batch)
    return batches


def reduce_knowledge_outputs(batch_outputs: list[dict[str, Any]], *, filename: str) -> dict[str, Any]:
    """Merge section-batch knowledge outputs, deduplicating while preserving distinct contexts."""
    formulas: list[dict[str, Any]] = []
    seen_formula_keys: set[tuple[str, str]] = set()
    definitions: list[dict[str, Any]] = []
    seen_defs: set[str] = set()
    concepts: list[dict[str, Any]] = []
    seen_concepts: set[str] = set()

    for out in batch_outputs:
        for f in out.get("formulas") or []:
            if not isinstance(f, dict):
                continue
            latex = str(f.get("latex") or "").strip().strip("$").strip()
            if not latex:
                continue
            ctx = str(f.get("context") or "").strip().lower()[:60]
            key = (latex.replace(" ", ""), ctx)
            if key in seen_formula_keys:
                continue
            seen_formula_keys.add(key)
            formulas.append(
                {
                    "name": str(f.get("name") or "Formula"),
                    "latex": latex,
                    "variables": list(f.get("variables") or []),
                    "context": str(f.get("context") or ""),
                    "source_ref": str(f.get("source_ref") or filename),
                    "origin": "source_extracted",
                }
            )
        for d in out.get("definitions") or []:
            if not isinstance(d, dict):
                continue
            term = str(d.get("term") or "").strip()
            if not term or term.lower() in seen_defs:
                continue
            seen_defs.add(term.lower())
            definitions.append(
                {
                    "term": term,
                    "statement": str(d.get("statement") or ""),
                    "source_ref": str(d.get("source_ref") or filename),
                    "origin": "source_extracted",
                }
            )
        for c in out.get("concepts") or []:
            if not isinstance(c, dict):
                continue
            title = str(c.get("title") or "").strip()
            if not title or title.lower() in seen_concepts:
                continue
            seen_concepts.add(title.lower())
            concepts.append(
                {
                    "title": title,
                    "summary": str(c.get("summary") or ""),
                    "prerequisites": list(c.get("prerequisites") or []),
                    "related_to": list(c.get("related_to") or []),
                    "source_ref": str(c.get("source_ref") or filename),
                    "origin": "source_extracted",
                }
            )

    return {
        "formulas": formulas,
        "definitions": definitions,
        "concepts": concepts,
    }


@dataclass(frozen=True)
class SourceContentContext:
    """Verified original source content loaded from PostgreSQL for workflow processing."""

    source_id: uuid.UUID
    user_id: uuid.UUID
    filename: str
    mime_type: str
    content_bytes: bytes
    sha256: str
    content_version: int


@dataclass
class MapReduceJobRunner:
    """Runs durable, resumable Map-Reduce analysis against an AnalysisJob record."""

    session_factory: async_sessionmaker[AsyncSession]
    settings: Settings
    provider_override: AIProvider | None = None

    async def _call_provider(
        self,
        provider: AIProvider,
        *,
        operation: str,
        task_input: dict[str, Any],
        required_capabilities: tuple[str, ...],
    ) -> tuple[dict[str, Any], str]:
        if hasattr(provider, "agenerate_structured"):
            return await provider.agenerate_structured(  # type: ignore[attr-defined]
                operation=operation,
                task_input=task_input,
                required_capabilities=required_capabilities,
            )
        return await asyncio.to_thread(
            provider.generate_structured,
            operation=operation,
            task_input=task_input,
            required_capabilities=required_capabilities,
        )

    async def run_job(self, *, job_id: uuid.UUID, user_id: uuid.UUID) -> None:
        async with self.session_factory() as session:
            jobs_repo = AnalysisJobRepository(session)
            job = await jobs_repo.get_by_id_and_owner(job_id, user_id=user_id)
            if job.cancellation_requested or job.status == "CANCELLED":
                if job.status != "CANCELLED":
                    jobs_repo.transition(job, "CANCELLED", stage="cancelled")
                    await session.commit()
                return

            if job.status not in {"RUNNING", "RETRYING"}:
                jobs_repo.transition(job, "RUNNING", stage="loading_document")
                await session.commit()

            sources_repo = SourceRecordRepository(session)
            artifacts_repo = LearningArtifactRepository(session)
            source_rec = await sources_repo.get_by_id_and_owner(job.source_id, user_id=user_id)
            expected_version = int((source_rec.metadata_json or {}).get("document_version") or 1)
            expected_sha = job.source_content_hash or source_rec.checksum

            # Retrieve & verify original file bytes from PostgreSQL (never local filesystem)
            if (
                source_rec.storage_reference.startswith("postgres://")
                or self.settings.file_storage_backend == "postgres"
            ):
                blob_storage = PostgresBlobStorageProvider(session, user_id=user_id)
                try:
                    raw_bytes = await blob_storage.retrieve(
                        source_id=source_rec.id,
                        user_id=user_id,
                        expected_sha256=expected_sha,
                        expected_version=expected_version,
                    )
                    _source_ctx = SourceContentContext(
                        source_id=source_rec.id,
                        user_id=user_id,
                        filename=source_rec.original_filename,
                        mime_type=source_rec.media_type,
                        content_bytes=raw_bytes,
                        sha256=expected_sha,
                        content_version=expected_version,
                    )
                except StorageError as exc:
                    jobs_repo.transition(
                        job,
                        "FAILED",
                        stage="loading_document",
                        error_category=exc.error_code,
                        safe_error_message=exc.message,
                    )
                    await session.commit()
                    return
            ulr_map = await load_user_ulr_documents(session, user_id=user_id, limit=100)
            pair = ulr_map.get(str(job.source_id))
            if pair is None:
                jobs_repo.transition(
                    job,
                    "FAILED",
                    stage="loading_document",
                    error_category="ULR_NOT_FOUND",
                    safe_error_message="ULR representation not found for this material.",
                )
                await session.commit()
                return

            ulr_doc = pair[1]
            hdoc = build_hierarchical_document(ulr_doc)
            batches = group_chunks_into_batches(hdoc.sections)
            manifest = job.coverage_manifest or build_coverage_manifest(hdoc)
            total_units = max(1, len(batches) + 3)  # N map knowledge batches + 1 summary reduce + 2 quiz batches
            job.total_units = total_units
            job.coverage_manifest = manifest
            await session.commit()

            provider = resolve_ai_provider(
                self.settings,
                self.provider_override,
                session=session,
                user_id=user_id,
            )

            existing_steps = {s.step_key: s for s in job.steps}
            sem = asyncio.Semaphore(2)
            map_results: list[dict[str, Any]] = []
            failed_sections: list[str] = []

            async def _process_batch(idx: int, batch_sections: list[dict[str, Any]]) -> None:
                step_key = f"map_knowledge_b{idx}"
                prev = existing_steps.get(step_key)
                if prev is not None and prev.status == "COMPLETED" and prev.output_payload:
                    map_results.append(prev.output_payload)
                    return

                async with sem:
                    doc_ctx = {
                        "source_id": hdoc.source_id,
                        "filename": hdoc.filename,
                        "total_pages": hdoc.total_pages,
                        "outline": list(hdoc.outline),
                        "sections": batch_sections,
                    }
                    try:
                        payload, model_id = await self._call_provider(
                            provider,
                            operation="CURATE_KNOWLEDGE",
                            task_input={"filename": hdoc.filename, "document_context": doc_ctx},
                            required_capabilities=("reasoning", "structured_json"),
                        )
                        job.model_id = model_id
                        await jobs_repo.upsert_step(
                            job_id=job.id,
                            step_key=step_key,
                            stage_name="map_knowledge",
                            section_id=",".join(str(s["section_id"]) for s in batch_sections)[:60],
                            content_hash=hdoc.content_hash,
                            status="COMPLETED",
                            output_payload=payload,
                        )
                        map_results.append(payload)
                        for s in manifest.get("sections", []):
                            if any(str(b["section_id"]).startswith(str(s["section_id"])) for b in batch_sections):
                                s["processing_status"] = "completed"
                    except Exception as exc:
                        await jobs_repo.upsert_step(
                            job_id=job.id,
                            step_key=step_key,
                            stage_name="map_knowledge",
                            section_id=",".join(str(s["section_id"]) for s in batch_sections)[:60],
                            content_hash=hdoc.content_hash,
                            status="FAILED",
                            error_message=str(exc)[:300],
                        )
                        failed_sections.extend(str(b["section_id"]) for b in batch_sections)
                        for s in manifest.get("sections", []):
                            if any(str(b["section_id"]).startswith(str(s["section_id"])) for b in batch_sections):
                                s["processing_status"] = "failed"

            job.current_stage = "map_knowledge"
            await session.commit()
            for idx, batch in enumerate(batches, start=1):
                await session.refresh(job)
                if job.cancellation_requested:
                    jobs_repo.transition(job, "CANCELLED", stage="cancelled")
                    await session.commit()
                    return
                await _process_batch(idx, batch)
                job.progress_count = min(total_units, idx)
                await session.commit()

            # Update manifest counters
            secs_meta = manifest.get("sections", [])
            manifest["processed_sections"] = sum(1 for s in secs_meta if s.get("processing_status") == "completed")
            manifest["failed_sections"] = sum(1 for s in secs_meta if s.get("processing_status") == "failed")
            manifest["coverage_status"] = "partial" if manifest["failed_sections"] > 0 else "complete"
            job.coverage_manifest = manifest

            if not map_results and batches:
                jobs_repo.transition(
                    job,
                    "FAILED",
                    stage="map_knowledge",
                    error_category="AI_PROVIDER_ERROR",
                    safe_error_message="All knowledge extraction batches failed.",
                )
                await session.commit()
                return

            reduced_knowledge = reduce_knowledge_outputs(map_results, filename=hdoc.filename)

            # Reduce Summary stage (uses full outline + all batch extracts or full context)
            summary_step_key = "reduce_summary"
            prev_sum = existing_steps.get(summary_step_key)
            if prev_sum is not None and prev_sum.status == "COMPLETED" and prev_sum.output_payload:
                summary_payload = prev_sum.output_payload
            else:
                job.current_stage = "reduce_summary"
                await session.commit()
                try:
                    sum_ctx = hdoc.to_shared_context_dict(max_sections=60, max_chars_per_section=2500)
                    summary_payload, _mid = await self._call_provider(
                        provider,
                        operation="CURATE_SUMMARY",
                        task_input={"filename": hdoc.filename, "document_context": sum_ctx},
                        required_capabilities=("reasoning", "structured_json"),
                    )
                    await jobs_repo.upsert_step(
                        job_id=job.id,
                        step_key=summary_step_key,
                        stage_name="reduce_summary",
                        status="COMPLETED",
                        output_payload=summary_payload,
                    )
                except Exception as exc:
                    summary_payload = {
                        "title": hdoc.filename,
                        "central_idea": "",
                        "chapter_overview": "",
                        "key_takeaways": [],
                        "exam_highlights": [],
                    }
                    await jobs_repo.upsert_step(
                        job_id=job.id,
                        step_key=summary_step_key,
                        stage_name="reduce_summary",
                        status="FAILED",
                        error_message=str(exc)[:300],
                    )
                    failed_sections.append("summary")
            job.progress_count = min(total_units, len(batches) + 1)
            await session.commit()

            # Quiz batches (2 x 26)
            quiz_questions: list[dict[str, Any]] = []
            seen_prompts: set[str] = set()
            quiz_ctx = hdoc.to_shared_context_dict(max_sections=60, max_chars_per_section=2200)
            for b_idx in (1, 2):
                await session.refresh(job)
                if job.cancellation_requested:
                    jobs_repo.transition(job, "CANCELLED", stage="cancelled")
                    await session.commit()
                    return
                q_step_key = f"curate_quiz_b{b_idx}"
                prev_q = existing_steps.get(q_step_key)
                if prev_q is not None and prev_q.status == "COMPLETED" and prev_q.output_payload:
                    raw_qs = list(prev_q.output_payload.get("questions") or [])
                else:
                    job.current_stage = f"curate_quiz_b{b_idx}"
                    await session.commit()
                    try:
                        q_payload, _ = await self._call_provider(
                            provider,
                            operation="CURATE_QUIZ_BATCH",
                            task_input={
                                "filename": hdoc.filename,
                                "batch_index": b_idx,
                                "count": 26,
                                "document_context": quiz_ctx,
                            },
                            required_capabilities=("reasoning", "structured_json"),
                        )
                        raw_qs = list(q_payload.get("questions") or [])
                        await jobs_repo.upsert_step(
                            job_id=job.id,
                            step_key=q_step_key,
                            stage_name="curate_quiz",
                            status="COMPLETED",
                            output_payload=q_payload,
                        )
                    except Exception as exc:
                        raw_qs = []
                        failed_sections.append(q_step_key)
                        await jobs_repo.upsert_step(
                            job_id=job.id,
                            step_key=q_step_key,
                            stage_name="curate_quiz",
                            status="FAILED",
                            error_message=str(exc)[:300],
                        )
                for raw_q in raw_qs:
                    if not isinstance(raw_q, dict):
                        continue
                    prompt = str(raw_q.get("prompt") or "").strip()
                    options = [str(o).strip() for o in (raw_q.get("options") or []) if str(o).strip()]
                    correct = str(raw_q.get("correct_answer") or "").strip()
                    if not prompt or len(options) < 2 or not correct:
                        continue
                    norm_p = " ".join(prompt.lower().split())
                    if norm_p in seen_prompts:
                        continue
                    seen_prompts.add(norm_p)
                    if correct not in options:
                        options[0] = correct
                    idx_num = len(quiz_questions) + 1
                    quiz_questions.append(
                        {
                            "q_id": str(raw_q.get("q_id") or f"Q_{idx_num:02d}"),
                            "a_id": str(raw_q.get("a_id") or f"A_{idx_num:02d}"),
                            "question_id": f"q_{idx_num}",
                            "question_type": "mcq",
                            "prompt": prompt,
                            "options": options[:4],
                            "correct_answer": correct,
                            "concept": str(raw_q.get("concept") or "Core Concept"),
                            "explanation": str(raw_q.get("explanation") or ""),
                            "source_reference": str(raw_q.get("source_ref") or hdoc.filename),
                        }
                    )
                    if len(quiz_questions) >= 50:
                        break
                job.progress_count = min(total_units, len(batches) + 1 + b_idx)
                await session.commit()

            # Persist artifacts idempotently
            sum_art = await artifacts_repo.create(
                user_id=user_id,
                artifact_type="MaterialSummary",
                content={
                    "_cache_key": f"mat_summary:{job.source_id}:{hdoc.content_hash}",
                    "source_id": str(job.source_id),
                    "filename": hdoc.filename,
                    **summary_payload,
                },
                source_references=[{"source_id": str(job.source_id), "filename": hdoc.filename}],
            )
            know_art = await artifacts_repo.create(
                user_id=user_id,
                artifact_type="MaterialKnowledge",
                content={
                    "_cache_key": f"mat_knowledge:{job.source_id}:{hdoc.content_hash}",
                    "source_id": str(job.source_id),
                    "filename": hdoc.filename,
                    **reduced_knowledge,
                },
                source_references=[{"source_id": str(job.source_id), "filename": hdoc.filename}],
            )
            quiz_art = await artifacts_repo.create(
                user_id=user_id,
                artifact_type="MaterialQuizBank",
                content={
                    "_cache_key": f"mat_quiz50:{job.source_id}:{hdoc.content_hash}",
                    "source_id": str(job.source_id),
                    "filename": hdoc.filename,
                    "question_count": len(quiz_questions),
                    "questions": quiz_questions,
                },
                source_references=[{"source_id": str(job.source_id), "filename": hdoc.filename}],
            )

            job.result_artifacts = {
                "summary_artifact_id": str(sum_art.id),
                "knowledge_artifact_id": str(know_art.id),
                "quiz_bank_artifact_id": str(quiz_art.id),
                "question_count": len(quiz_questions),
                "formula_count": len(reduced_knowledge["formulas"]),
                "concept_count": len(reduced_knowledge["concepts"]),
            }

            final_status = "PARTIAL" if failed_sections else "COMPLETED"
            jobs_repo.transition(
                job,
                final_status,
                stage="completed" if final_status == "COMPLETED" else "partial_completed",
                progress_count=total_units,
                safe_error_message=(
                    f"Partial completion: {len(failed_sections)} stage(s) failed and can be retried."
                    if failed_sections
                    else None
                ),
            )
            await session.commit()
