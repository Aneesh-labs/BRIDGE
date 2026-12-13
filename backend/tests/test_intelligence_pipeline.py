"""Tests for Notes Intelligence, parallel Section Analysis, caching, and grounded Quiz Intelligence."""

from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from app.api.routes.learn import _get_analysis_service
from app.core.config import Settings
from app.core.security import create_access_token
from app.db.session import get_db_session
from app.main import create_app
from app.repositories.domain import LearningArtifactRepository, SourceRecordRepository
from app.services.document_analysis_service import DocumentAnalysisService
from app.ulr.schema import (
    ULRConcept,
    ULRDefinition,
    ULRDocument,
    ULREquation,
    ULRExplanation,
    ULRSourceReference,
)


class _AsyncMockAIProvider:
    """Fake async provider tracking call count, concurrency, and token usage."""

    def __init__(self, *, delay_seconds: float = 0.03) -> None:
        self.delay_seconds = delay_seconds
        self.calls: list[str] = []
        self.provider_name = "mock_async_gemini"
        self.last_metadata = None

    def generate_structured(self, *, operation: str, task_input: dict[str, Any], required_capabilities: tuple[str, ...]):
        raise AssertionError("Expected async agenerate_structured to be called")

    async def agenerate_structured(
        self,
        *,
        operation: str,
        task_input: dict[str, Any],
        required_capabilities: tuple[str, ...],
    ) -> tuple[dict[str, Any], str]:
        self.calls.append(operation)
        await asyncio.sleep(self.delay_seconds)
        if operation == "CURATE_SUMMARY":
            return (
                {
                    "title": "Chapter 4: Motion",
                    "central_idea": "Motion is described by velocity, acceleration, and Newton's laws.",
                    "chapter_overview": "Covers kinematics and dynamics.",
                    "key_takeaways": ["F = m * a"],
                    "exam_highlights": ["Distinguish speed vs velocity"],
                },
                "models/gemini-4-hydrogen",
            )
        if operation == "CURATE_KNOWLEDGE":
            return (
                {
                    "formulas": [{"name": "Newton's Second Law", "latex": "F = ma", "variables": ["F", "m", "a"], "context": "Dynamics", "source_ref": "p. 2"}],
                    "definitions": [{"term": "Velocity", "statement": "Rate of change of displacement.", "source_ref": "p. 1"}],
                    "concepts": [{"title": "Newton's Second Law", "summary": "Force causes acceleration.", "prerequisites": ["Velocity"], "related_to": ["Inertia"], "source_ref": "p. 2"}],
                },
                "models/gemini-4-hydrogen",
            )
        if operation == "CURATE_QUIZ_BATCH":
            b = int(task_input.get("batch_index", 1))
            slots = list(task_input.get("blueprint_slots") or [])
            cnt = int(task_input.get("count", len(slots) or 25))
            topics = [
                "acceleration", "momentum", "inertia", "impulse", "work", "kinetic energy",
                "potential energy", "power", "friction", "gravity", "torque", "equilibrium",
                "displacement", "velocity", "projectile", "centripetal", "tension", "normal force",
            ]
            scenarios = [
                "a glider on a frictionless air track",
                "a rocket expelling exhaust gas in deep space",
                "a pendulum swinging through its lowest point",
                "a block sliding down an inclined plane",
                "a satellite orbiting Earth in circular motion",
                "a spring-mass oscillator on a horizontal table",
                "a car braking to rest on wet asphalt",
                "an elevator accelerating upward with a passenger",
                "a projectile launched at forty-five degrees",
                "a flywheel spinning under constant torque",
            ]
            verbs = [
                "determine why", "predict how", "identify the flaw when", "compare how",
                "evaluate whether", "explain why", "calculate the ratio when",
            ]
            questions = []
            for i in range(1, cnt + 1):
                slot = slots[i - 1] if i - 1 < len(slots) else {}
                topic_word = topics[((b - 1) * 11 + i * 3) % len(topics)]
                scen = scenarios[((b - 1) * 7 + i * 2) % len(scenarios)]
                verb = verbs[((b - 1) * 5 + i * 3) % len(verbs)]
                concept_name = f"{slot.get('concept') or 'Concept'}_{b}_{i}"
                uid_tag = f"exp{b}n{i}"
                questions.append(
                    {
                        "q_id": f"Q{b}_{i:02d}",
                        "a_id": f"A{b}_{i:02d}",
                        "prompt": f"During {scen} ({uid_tag}), {verb} {topic_word} responds to {concept_name} at trial {b * 100 + i}?",
                        "options": [
                            f"Result {b}-{i} changes inversely with k",
                            f"Result {b}-{i} remains constant",
                            f"Result {b}-{i} doubles linearly",
                            f"Result {b}-{i} quadruples",
                        ],
                        "correct_answer": f"Result {b}-{i} changes inversely with k",
                        "concept": concept_name,
                        "difficulty": str(slot.get("difficulty") or "medium"),
                        "bloom_level": str(slot.get("bloom_level") or "apply"),
                        "archetype": str(slot.get("archetype") or "proportional_scaling"),
                        "explanation": f"By F = m*a in scenario {b}-{i}, parameter k={b * 10 + i} scales the response.",
                        "source_ref": f"motion.pdf - Section {((i - 1) % 3) + 1}",
                    }
                )
            return ({"batch_index": b, "questions": questions}, "models/gemini-4-hydrogen")
        if operation == "ANALYZE_NOTES":
            return (
                {
                    "title": "Chapter 4: Motion",
                    "central_idea": "Motion is described by displacement, velocity, acceleration, and Newton's laws.",
                    "definitions": [
                        {"term": "Velocity", "statement": "Rate of change of displacement.", "source_ref": "p. 1"}
                    ],
                    "terminology": [{"term": "Inertia", "meaning": "Resistance to change in motion."}],
                    "principles_and_laws": [
                        {"name": "Newton's Second Law", "statement": "F = m * a", "source_ref": "p. 2"}
                    ],
                    "equations": [{"expression": "F = m * a", "variables": ["F", "m", "a"], "usage": "Dynamics", "source_ref": "p. 2"}],
                    "derivations": [{"title": "Uniform Acceleration", "steps": ["v = u + at"]}],
                    "examples": [{"title": "Falling Body", "walkthrough": "a = g", "source_ref": "p. 3"}],
                    "important_facts": ["Net force determines acceleration."],
                    "concept_relationships": [{"from": "Force", "relation": "causes", "to": "Acceleration"}],
                    "common_misconceptions": [{"misconception": "Force is needed for constant velocity", "correction": "Only net force changes velocity."}],
                    "exam_points": ["Distinguish speed from velocity."],
                    "supplementary_notes": [],
                },
                "models/gemini-4-hydrogen",
            )
        if operation == "ANALYZE_SECTION":
            sec = task_input["section"]
            return (
                {
                    "section_id": sec["section_id"],
                    "title": sec["title"],
                    "source_location": f"pp. {sec.get('page_start', 1)}",
                    "core_objective": f"Understand {sec['title']}",
                    "key_concepts": [sec["title"]],
                    "detailed_explanation": f"Grounded analysis of {sec['title']}",
                    "logical_structure": ["Definition", "Equation", "Example"],
                    "important_relationships": ["Connects to prior kinematics"],
                    "equations_and_examples": [],
                    "prerequisites": ["Vectors"],
                    "connections_to_other_sections": ["Follows chapter outline"],
                    "potential_misunderstandings": ["Sign conventions"],
                    "understanding_questions": [{"question": "Why?", "expected_insight": "Vector direction."}],
                },
                "models/gemini-4-hydrogen",
            )
        if operation == "QUIZ":
            return (
                {
                    "source_label": task_input["source_label"],
                    "difficulty": task_input["difficulty"],
                    "questions": [
                        {
                            "question_id": "q1",
                            "question_type": "mcq",
                            "category": "conceptual",
                            "difficulty": "medium",
                            "concept": "Newton's Second Law",
                            "source_reference": "motion.pdf p. 2",
                            "prompt": "What happens to acceleration if net force doubles?",
                            "options": ["Doubles", "Halves", "Stays same", "Zero"],
                            "correct_answer": "Doubles",
                            "explanation": "F = m * a so a is proportional to F.",
                        },
                        {
                            "question_id": "q2_dup",
                            "question_type": "mcq",
                            "category": "conceptual",
                            "difficulty": "medium",
                            "concept": "Newton's Second Law",
                            "source_reference": "motion.pdf p. 2",
                            "prompt": "What happens to acceleration if net force doubles?",
                            "options": ["Doubles", "Halves", "Stays same", "Zero"],
                            "correct_answer": "Doubles",
                            "explanation": "Duplicate should be removed.",
                        },
                        {
                            "question_id": "q3",
                            "question_type": "numerical",
                            "category": "numerical",
                            "difficulty": "medium",
                            "concept": "Newton's Second Law",
                            "source_reference": "motion.pdf p. 2",
                            "prompt": "Find F for m=2 kg and a=3 m/s^2.",
                            "options": [],
                            "correct_answer": "6",
                            "explanation": "F = 2 * 3 = 6 N.",
                        },
                    ],
                },
                "models/gemini-4-hydrogen",
            )
        raise AssertionError(f"Unexpected op: {operation}")


def _build_multi_section_ulr(source_id: uuid.UUID) -> ULRDocument:
    concepts = []
    explanations = []
    for idx in range(1, 4):
        ref = ULRSourceReference(
            source_id=str(source_id),
            filename="motion.pdf",
            page_number=idx,
            section_path=(f"4.{idx} Section {idx}",),
            segment_id=f"seg_{idx}",
        )
        concepts.append(ULRConcept(id=f"c{idx}", source_ref=ref, extraction_method="pymupdf", title=f"4.{idx} Section {idx}"))
        explanations.append(
            ULRExplanation(
                id=f"ex{idx}",
                source_ref=ref,
                extraction_method="pymupdf",
                topic=f"4.{idx} Section {idx}",
                body=f"Detailed physics content for section {idx} with F = m * a.",
            )
        )
    ref1 = concepts[0].source_ref
    return ULRDocument(
        source_id=str(source_id),
        concepts=tuple(concepts),
        definitions=(
            ULRDefinition(id="d1", source_ref=ref1, extraction_method="pymupdf", term="Velocity", statement="Rate of change of displacement."),
        ),
        equations=(
            ULREquation(id="eq1", source_ref=ref1, extraction_method="pymupdf", expression="F = m * a", context="Second law"),
        ),
        explanations=tuple(explanations),
    )


def test_notes_caching_parallel_sections_and_single_call_quiz(monkeypatch) -> None:
    settings = Settings(environment="testing", gemini_api_key="test-key")
    app = create_app(settings)
    user_id = uuid.uuid4()
    source_id = uuid.uuid4()
    ulr_doc = _build_multi_section_ulr(source_id)
    now = datetime.now(timezone.utc)
    provider = _AsyncMockAIProvider(delay_seconds=0.05)

    artifacts: dict[uuid.UUID, SimpleNamespace] = {
        uuid.uuid4(): SimpleNamespace(
            id=uuid.uuid4(),
            user_id=user_id,
            artifact_type="ULRDocument",
            content=ulr_doc.model_dump(mode="json"),
            source_references=[{"source_id": str(source_id), "filename": "motion.pdf"}],
            created_at=now,
        )
    }

    async def fake_get_source(self, rec_id: uuid.UUID, *, user_id: uuid.UUID):
        return SimpleNamespace(
            id=source_id,
            user_id=user_id,
            original_filename="motion.pdf",
            media_type="application/pdf",
            file_size=4096,
            processing_status="completed",
            created_at=now,
        )

    async def fake_create_artifact(self, *, user_id: uuid.UUID, artifact_type: str, content: dict, source_references=None, session_id=None, task_id=None):
        aid = uuid.uuid4()
        rec = SimpleNamespace(
            id=aid,
            user_id=user_id,
            artifact_type=artifact_type,
            content=content,
            source_references=source_references or [],
            created_at=now,
        )
        artifacts[aid] = rec
        return rec

    async def fake_list_artifacts(self, user_id: uuid.UUID, *, limit: int = 20, offset: int = 0):
        return [a for a in artifacts.values() if a.user_id == user_id]

    monkeypatch.setattr(SourceRecordRepository, "get_by_id_and_owner", fake_get_source)
    monkeypatch.setattr(LearningArtifactRepository, "create", fake_create_artifact)
    monkeypatch.setattr(LearningArtifactRepository, "list_by_owner", fake_list_artifacts)

    async def _fake_session():
        yield SimpleNamespace()

    def _fake_analysis():
        return DocumentAnalysisService(session=SimpleNamespace(), settings=settings, provider_override=provider)

    app.dependency_overrides[get_db_session] = _fake_session
    app.dependency_overrides[_get_analysis_service] = _fake_analysis

    token = create_access_token(user_id=user_id, email="s@b.edu", secret_key=settings.jwt_secret_key.get_secret_value())
    headers = {"Authorization": f"Bearer {token}"}
    client = TestClient(app)

    # 1. Analyse Notes: Summary + Knowledge + Assessment Engine small batches = 50 curated MCQs, then instant cache hit
    r1 = client.post("/api/v1/learn/analyze-notes", headers=headers, json={"source_id": str(source_id)})
    assert r1.status_code == 200
    assert r1.json()["perf"]["llm_calls"] >= 4
    assert r1.json()["perf"]["cache_hit"] is False
    assert r1.json()["content"]["question_count"] == 50
    assert r1.json()["content"]["summary"]["central_idea"]

    r2 = client.post("/api/v1/learn/analyze-notes", headers=headers, json={"source_id": str(source_id)})
    assert r2.status_code == 200
    assert r2.json()["perf"]["llm_calls"] == 0
    assert r2.json()["perf"]["cache_hit"] is True

    # 1b. Multi-PDF Practice session draws from pre-curated 50-question bank (0 LLM calls)
    r_prac = client.post(
        "/api/v1/learn/practice/session",
        headers=headers,
        json={"source_ids": [str(source_id)], "count": 15},
    )
    assert r_prac.status_code == 200
    assert r_prac.json()["perf"]["llm_calls"] == 0
    assert len(r_prac.json()["content"]["questions"]) == 15

    # 2. Parallel Section Analysis: 3 sections with 50ms sleep each run concurrently (< 140ms)
    t0 = time.perf_counter()
    r_sec = client.post("/api/v1/learn/analyze-sections", headers=headers, json={"source_id": str(source_id)})
    elapsed = time.perf_counter() - t0
    assert r_sec.status_code == 200
    assert r_sec.json()["content"]["section_count"] == 3
    assert r_sec.json()["perf"]["llm_calls"] == 3
    assert elapsed < 0.14  # Parallelism check (3 * 50ms sequential would be >= 150ms)

    # 3. Single-call Quiz Intelligence + deduplication
    calls_before = len(provider.calls)
    r_quiz = client.post(
        "/api/v1/learn/quiz",
        headers=headers,
        json={"topic": "Newton's Second Law", "count": 3, "source_ids": [str(source_id)]},
    )
    assert r_quiz.status_code == 200
    assert len(provider.calls) - calls_before == 1
    assert len(r_quiz.json()["content"]["questions"]) == 2  # Duplicate removed!
