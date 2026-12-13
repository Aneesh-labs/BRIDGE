"""Tests for Phases 4-8: unified Gateway routing, ULR knowledge validation, Hybrid RRF retrieval, BLOL, and Eval."""

from __future__ import annotations

import asyncio
import uuid
from types import SimpleNamespace
from typing import Any

from app.ai.gateway import GatewayAIProviderAdapter
from app.ai.prompts.eval_harness import run_knowledge_extraction_benchmark
from app.bridge_language.providers import DeterministicFakeProvider
from app.bridge_language.storage import StoredMaterial
from app.core.config import Settings
from app.services.context_retrieval import ContextRetrievalService
from app.services.learning_api_service import resolve_ai_provider
from app.services.learning_orchestrator import LearningOrchestrator
from app.ulr.knowledge_validator import validate_curated_knowledge, validate_curated_questions
from app.ulr.schema import ULRConcept, ULRDefinition, ULRDocument, ULREquation, ULRSourceReference


def test_resolve_ai_provider_unifies_through_gateway_when_session_present() -> None:
    settings = Settings(environment="testing", byok_enabled=False)
    fake_session = SimpleNamespace()
    uid = uuid.uuid4()
    prov = resolve_ai_provider(settings, session=fake_session, user_id=uid)  # type: ignore[arg-type]
    assert isinstance(prov, GatewayAIProviderAdapter)


def test_blol_learning_orchestrator_works_with_gateway_adapter(monkeypatch: Any) -> None:
    uid = uuid.uuid4()
    fake_gw = SimpleNamespace()

    async def _fake_exec(*, session: Any, user_id: uuid.UUID, request: Any, bridge_managed_fallback: Any = None) -> Any:
        return await bridge_managed_fallback(request)

    fake_gw.execute_for_user = _fake_exec

    adapter = GatewayAIProviderAdapter(
        gateway=fake_gw,  # type: ignore[arg-type]
        session=SimpleNamespace(),  # type: ignore[arg-type]
        user_id=uid,
        fallback_provider=DeterministicFakeProvider(),
    )
    orch = LearningOrchestrator(provider=adapter)
    mat = StoredMaterial(
        material_id="mat-1",
        owner_user_id=str(uid),
        title="Kinematics.pdf",
        total_pages=1,
        page_texts={1: "Velocity is rate of change of displacement."},
    )
    res = orch.run_blol_with_ulr_context(
        user_id=uid,
        session_id="sess-1",
        blol_source='blol "0.1"\nlet r = EXPLAIN "Velocity" { depth: intermediate }',
        query="Velocity",
        ulr_docs=[],
        materials=[mat],
        permissions=frozenset({"ai:generate", "material:read", "artifact:write", "session:write"}),
        capabilities=frozenset({"reasoning", "structured_json", "ai_generation"}),
    )
    assert len(res.blol_result.artifacts) >= 1


def test_ulr_knowledge_and_question_validation() -> None:
    bad_know = {"formulas": [{"name": "Broken", "latex": r"\frac{1}{2"}], "definitions": [{"term": "", "statement": "x"}]}
    rep = validate_curated_knowledge(bad_know)
    assert rep.valid is False
    assert any("unbalanced" in e for e in rep.errors)

    good_q = [
        {
            "q_id": "Q1",
            "prompt": "What is SI unit of velocity?",
            "options": ["m/s", "m", "s", "N"],
            "correct_answer": "m/s",
            "source_reference": "Ch4.pdf",
        }
    ]
    assert validate_curated_questions(good_q).valid is True


def test_hybrid_rrf_retrieval_prioritizes_definitions_and_exact_phrases() -> None:
    uid = uuid.uuid4()
    sref = ULRSourceReference(source_id="s1", filename="Ch5.pdf", page_number=3, segment_id="seg1")
    doc = ULRDocument(
        source_id="s1",
        concepts=[ULRConcept(id="c1", title="Mixtures", summary="Overview of mixtures.", source_ref=sref, extraction_method="t")],
        definitions=[ULRDefinition(id="d1", term="Solubility", statement="Solubility is the maximum solute dissolved in solvent.", source_ref=sref, extraction_method="t")],
        equations=[ULREquation(id="eq1", expression="m/m = (solute/solution)*100", context="concentration", source_ref=sref, extraction_method="t")],
    )
    retriever = ContextRetrievalService(hybrid_enabled=True)
    ctx = retriever.retrieve(user_id=uid, query="Solubility", ulr_docs=[(uid, doc)])
    assert len(ctx.items) >= 1
    assert ctx.items[0].item_id == "d1"


def test_knowledge_extraction_benchmark() -> None:
    bench = run_knowledge_extraction_benchmark(
        predicted_knowledge={
            "formulas": [{"name": "Mass Percentage", "latex": "m/m"}],
            "definitions": [{"term": "Solution", "statement": "Uniform mixture"}],
        },
        predicted_questions=[
            {
                "q_id": "Q1",
                "prompt": "Q?",
                "options": ["A", "B", "C", "D"],
                "correct_answer": "A",
                "source_reference": "Ch5.pdf",
            }
        ],
        expected_formula_names={"Mass Percentage"},
        expected_definition_terms={"Solution"},
    )
    assert bench.formula_precision == 1.0
    assert bench.formula_recall == 1.0
    assert bench.mcq_validity_rate == 1.0
