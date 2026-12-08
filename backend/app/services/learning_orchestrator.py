"""End-to-end learning orchestration service connecting ULR, Context Retrieval, BLOL, and Assessment."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from ..bridge_language import (
    AIProvider,
    DeterministicFakeProvider,
    ExecutionContext,
    ExecutionEngine,
    ExecutionResult,
    InMemoryTestStorage,
    StoredMaterial,
    compile_blol,
    create_default_registry,
    register_vertical_slice_handlers,
)
from ..bridge_language.models import LearningSession as BLOLSession
from ..ulr.schema import ULRDocument
from .context_retrieval import ContextRetrievalService, RetrievedContext


@dataclass(frozen=True)
class OrchestratedWorkflowResult:
    retrieved_context: RetrievedContext
    blol_result: ExecutionResult


class LearningOrchestrator:
    """Connects ULR context retrieval with BLOL compilation, permission checks, and execution."""

    def __init__(self, *, provider: AIProvider | None = None) -> None:
        self._registry = create_default_registry()
        register_vertical_slice_handlers(self._registry)
        self._provider = provider or DeterministicFakeProvider()
        self._retriever = ContextRetrievalService()

    def run_blol_with_ulr_context(
        self,
        *,
        user_id: uuid.UUID,
        session_id: str,
        blol_source: str,
        query: str,
        ulr_docs: list[tuple[uuid.UUID, ULRDocument]],
        permissions: frozenset[str],
        capabilities: frozenset[str],
        materials: list[StoredMaterial] | None = None,
        idempotency_key: str | None = None,
    ) -> OrchestratedWorkflowResult:
        retrieved = self._retriever.retrieve(
            user_id=user_id,
            query=query,
            ulr_docs=ulr_docs,
        )

        storage = InMemoryTestStorage()
        storage.create_session(BLOLSession(session_id=session_id, user_id=str(user_id)))
        for mat in materials or ():
            storage.add_test_material(mat)

        plan = compile_blol(blol_source, registry=self._registry)
        ctx = ExecutionContext(
            user_id=str(user_id),
            session_id=session_id,
            permissions=permissions,
            available_capabilities=capabilities,
            idempotency_key=idempotency_key,
        )
        engine = ExecutionEngine(self._registry, storage, self._provider)
        blol_result = engine.execute(plan, ctx)

        return OrchestratedWorkflowResult(
            retrieved_context=retrieved,
            blol_result=blol_result,
        )
