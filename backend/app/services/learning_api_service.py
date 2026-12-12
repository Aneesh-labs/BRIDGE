"""Async application service bridging FastAPI routes, PostgreSQL ULR/artifacts, BLOL, and Gemini."""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..ai.gateway import AIGatewayService, GatewayAIProviderAdapter
from ..ai.gemini_provider import GeminiAIProvider
from ..bridge_language.errors import BLOLError, ProviderError
from ..bridge_language.models import (
    DefinitionArtifact,
    ExplanationArtifact,
    QuizArtifact,
)
from ..bridge_language.providers import AIProvider
from ..bridge_language.storage import StoredMaterial
from ..core.config import Settings
from ..core.exceptions import AppException
from ..repositories.domain import LearningArtifactRepository, LearningSessionRepository
from ..ulr.schema import ULRDocument
from .learning_orchestrator import LearningOrchestrator
from .ulr_query import load_user_ulr_documents

_DEFAULT_PERMISSIONS = frozenset(
    {
        "ai:generate",
        "material:read",
        "assessment:create",
        "learner:read",
        "artifact:write",
        "artifact:read",
        "session:write",
    }
)
_DEFAULT_CAPABILITIES = frozenset(
    {
        "reasoning",
        "structured_json",
        "ai_generation",
        "material_access",
        "artifact_storage",
    }
)


def _escape_blol_str(value: str) -> str:
    return json.dumps(value)


def _ulr_to_stored_material(source_id: str, owner_user_id: str, doc: ULRDocument) -> StoredMaterial:
    """Flatten a ULRDocument into bounded page text for BLOL material context."""
    lines: list[str] = []
    for c in doc.concepts[:40]:
        lines.append(f"Concept: {c.title}. {c.summary}")
    for d in doc.definitions[:40]:
        lines.append(f"Definition ({d.term}): {d.statement}")
    for eq in doc.equations[:30]:
        lines.append(f"Equation: {eq.expression} ({eq.context})")
    for ex in doc.explanations[:40]:
        lines.append(f"Explanation ({ex.topic}): {ex.body}")
    for eg in doc.examples[:20]:
        lines.append(f"Example ({eg.title}): {eg.body}")

    body = "\n".join(lines).strip() or f"Source {source_id} (no extracted text segments)."
    filename = (
        doc.concepts[0].source_ref.filename
        if doc.concepts
        else (doc.explanations[0].source_ref.filename if doc.explanations else f"{source_id}.txt")
    )
    return StoredMaterial(
        material_id=source_id,
        owner_user_id=owner_user_id,
        title=filename,
        total_pages=1,
        page_texts={1: body[:18000]},
    )


def resolve_ai_provider(
    settings: Settings,
    override: AIProvider | None = None,
    *,
    session: AsyncSession | None = None,
    user_id: uuid.UUID | None = None,
) -> AIProvider:
    if override is not None:
        return override
    bridge_managed: AIProvider | None = None
    if settings.gemini_api_key is not None and settings.gemini_api_key.get_secret_value().strip():
        bridge_managed = GeminiAIProvider(
            api_key=settings.gemini_api_key.get_secret_value(),
            preferred_model=settings.gemini_default_model,
            timeout_seconds=settings.gemini_timeout_seconds,
            max_retries=settings.gemini_max_retries,
        )
    if settings.byok_enabled and session is not None and user_id is not None:
        return GatewayAIProviderAdapter(
            gateway=AIGatewayService(settings=settings),
            session=session,
            user_id=user_id,
            fallback_provider=bridge_managed,
        )
    if bridge_managed is None:
        raise AppException(
            "GEMINI_API_KEY is not configured on the backend.",
            error_code="AI_PROVIDER_NOT_CONFIGURED",
            status_code=503,
        )
    return bridge_managed


class LearningAPIService:
    """Executes owner-scoped EXPLAIN, DEFINE, and QUIZ operations and persists artifacts."""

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
        self._sessions = LearningSessionRepository(session)
        self._artifacts = LearningArtifactRepository(session)

    async def _prepare_context(
        self,
        *,
        user_id: uuid.UUID,
        source_ids: list[uuid.UUID] | None,
    ) -> tuple[list[tuple[uuid.UUID, ULRDocument]], list[StoredMaterial]]:
        ulr_by_source = await load_user_ulr_documents(self._session, user_id=user_id, limit=50)
        selected_ids = {str(s) for s in source_ids} if source_ids else None

        ulr_docs: list[tuple[uuid.UUID, ULRDocument]] = []
        materials: list[StoredMaterial] = []

        for sid, (_art, doc) in ulr_by_source.items():
            if selected_ids is not None and sid not in selected_ids:
                continue
            try:
                uid = uuid.UUID(sid)
            except ValueError:
                uid = uuid.uuid4()
            ulr_docs.append((uid, doc))
            mat = _ulr_to_stored_material(sid, str(user_id), doc)
            materials.append(mat)

        if selected_ids is not None and not ulr_docs:
            raise AppException(
                "No matching uploaded materials found for this user.",
                error_code="RESOURCE_NOT_FOUND",
                status_code=404,
            )
        return ulr_docs, materials

    async def _run_blol(
        self,
        *,
        user_id: uuid.UUID,
        session_title: str,
        blol_source: str,
        query: str,
        source_ids: list[uuid.UUID] | None,
    ) -> tuple[uuid.UUID, Any, list[dict[str, Any]]]:
        provider = resolve_ai_provider(
            self._settings,
            self._provider_override,
            session=self._session,
            user_id=user_id,
        )
        ulr_docs, materials = await self._prepare_context(user_id=user_id, source_ids=source_ids)

        db_session = await self._sessions.create(
            user_id=user_id,
            title=session_title[:200],
        )

        orchestrator = LearningOrchestrator(provider=provider)
        try:
            result = await asyncio.to_thread(
                orchestrator.run_blol_with_ulr_context,
                user_id=user_id,
                session_id=str(db_session.id),
                blol_source=blol_source,
                query=query,
                ulr_docs=ulr_docs,
                permissions=_DEFAULT_PERMISSIONS,
                capabilities=_DEFAULT_CAPABILITIES,
                materials=materials,
            )
        except ProviderError as exc:
            raise AppException(
                str(exc),
                error_code=exc.code or "AI_PROVIDER_ERROR",
                status_code=502,
            ) from exc
        except BLOLError as exc:
            raise AppException(
                str(exc),
                error_code=exc.code or "BLOL_EXECUTION_ERROR",
                status_code=400,
            ) from exc

        artifact = result.blol_result.artifacts[-1]
        source_refs = [{"source_id": m.material_id, "filename": m.title} for m in materials]
        db_art = await self._artifacts.create(
            user_id=user_id,
            session_id=db_session.id,
            artifact_type=artifact.artifact_type,
            content=artifact.model_dump(mode="json"),
            source_references=source_refs,
        )
        return db_art.id, artifact, source_refs

    async def explain(
        self,
        *,
        user_id: uuid.UUID,
        topic: str,
        depth: str = "intermediate",
        style: str = "conceptual",
        include_derivation: bool = False,
        source_ids: list[uuid.UUID] | None = None,
    ) -> tuple[uuid.UUID, ExplanationArtifact]:
        ulr_docs, materials = await self._prepare_context(user_id=user_id, source_ids=source_ids)
        _ = ulr_docs
        blol_depth = "introductory" if depth == "beginner" else depth
        blol_style = "rigorous" if style == "formal" else style
        props = [f"depth: {blol_depth}", f"style: {blol_style}"]
        if include_derivation:
            props.append("include: [derivation]")
        if materials:
            mat_refs = ", ".join(f'material({_escape_blol_str(m.material_id)}, pages: 1..1)' for m in materials[:3])
            props.insert(0, f"using: [{mat_refs}]")

        blol = f'blol "0.1"\nEXPLAIN {_escape_blol_str(topic)} {{ {", ".join(props)} }}\n'
        art_id, artifact, _refs = await self._run_blol(
            user_id=user_id,
            session_title=f"Explain: {topic}",
            blol_source=blol,
            query=topic,
            source_ids=source_ids,
        )
        assert isinstance(artifact, ExplanationArtifact)
        return art_id, artifact

    async def define(
        self,
        *,
        user_id: uuid.UUID,
        term: str,
        formal: bool = False,
        source_ids: list[uuid.UUID] | None = None,
    ) -> tuple[uuid.UUID, DefinitionArtifact]:
        ulr_docs, materials = await self._prepare_context(user_id=user_id, source_ids=source_ids)
        _ = ulr_docs
        props = [f"formal: {'true' if formal else 'false'}"]
        if materials:
            mat_refs = ", ".join(f'material({_escape_blol_str(m.material_id)}, pages: 1..1)' for m in materials[:3])
            props.insert(0, f"using: [{mat_refs}]")

        blol = f'blol "0.1"\nDEFINE {_escape_blol_str(term)} {{ {", ".join(props)} }}\n'
        art_id, artifact, _refs = await self._run_blol(
            user_id=user_id,
            session_title=f"Define: {term}",
            blol_source=blol,
            query=term,
            source_ids=source_ids,
        )
        assert isinstance(artifact, DefinitionArtifact)
        return art_id, artifact

    async def generate_quiz(
        self,
        *,
        user_id: uuid.UUID,
        topic: str,
        count: int = 3,
        difficulty: str = "medium",
        source_ids: list[uuid.UUID] | None = None,
    ) -> tuple[uuid.UUID, QuizArtifact]:
        ulr_docs, materials = await self._prepare_context(user_id=user_id, source_ids=source_ids)
        _ = ulr_docs
        diff_map = {"beginner": "easy", "intermediate": "medium", "advanced": "hard"}
        blol_diff = diff_map.get(difficulty, difficulty)
        if materials:
            mat_refs = ", ".join(f'material({_escape_blol_str(m.material_id)}, pages: 1..1)' for m in materials[:3])
            blol = (
                f'blol "0.1"\n'
                f'let ctx = EXPLAIN {_escape_blol_str(topic)} {{ using: [{mat_refs}], depth: intermediate }}\n'
                f'QUIZ ctx {{ count: {count}, difficulty: {blol_diff}, types: [mcq, true_false] }}\n'
            )
        else:
            blol = (
                f'blol "0.1"\n'
                f'QUIZ {_escape_blol_str(topic)} {{ count: {count}, difficulty: {blol_diff}, types: [mcq, true_false] }}\n'
            )
        art_id, artifact, _refs = await self._run_blol(
            user_id=user_id,
            session_title=f"Quiz: {topic}",
            blol_source=blol,
            query=topic,
            source_ids=source_ids,
        )
        assert isinstance(artifact, QuizArtifact)
        return art_id, artifact
