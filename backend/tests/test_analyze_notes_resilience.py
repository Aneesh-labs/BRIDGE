"""Regression tests for Analyse Notes 429 pacing, LaTeX JSON repair, and partial cache reuse."""

from __future__ import annotations

import asyncio
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.ai.gemini_provider import _backoff_delay, _safe_json_loads
from app.bridge_language.errors import ProviderError
from app.bridge_language.providers import AIProvider
from app.core.config import Settings
from app.core.exceptions import AppException
from app.services.document_analysis_service import DocumentAnalysisService
from app.ulr.schema import ULRConcept, ULRDocument, ULRExplanation, ULRSourceReference


def test_safe_json_loads_repairs_unescaped_latex_backslashes() -> None:
    raw = r'{"latex": "\Delta v + \theta + \sqrt{x}", "title": "Kinematics"}'
    parsed = _safe_json_loads(raw)
    assert parsed["title"] == "Kinematics"
    assert "Delta" in parsed["latex"]


def test_backoff_delay_uses_longer_wait_for_rate_limits() -> None:
    d0 = _backoff_delay("429 RATE_LIMIT", 0)
    d1 = _backoff_delay("429 RATE_LIMIT", 1)
    assert d0 >= 1.5
    assert d1 >= 3.0


def test_analyze_material_full_maps_429_to_http_429(monkeypatch: Any) -> None:
    class _RateLimitedProvider(AIProvider):
        @property
        def provider_name(self) -> str:
            return "fake_429"

        def generate_structured(self, **kwargs: Any) -> tuple[dict[str, Any], str]:
            raise ProviderError("All 4 candidate model(s) failed (last reason: 429 RATE_LIMIT).", code="BLOL-A001")

    user_id = uuid.uuid4()
    source_id = uuid.uuid4()
    sref = ULRSourceReference(source_id=str(source_id), filename="Ch 4 Motion.pdf", page_number=1, segment_id="seg-1")
    ulr_doc = ULRDocument(
        source_id=str(source_id),
        concepts=[ULRConcept(id="c1", title="Motion", summary="Change in position.", source_ref=sref, extraction_method="test")],
        explanations=[ULRExplanation(id="e1", topic="Motion", body="v = u + at", source_ref=sref, extraction_method="test")],
    )

    class _FakeSourcesRepo:
        def __init__(self, _s: Any) -> None:
            pass

        async def get_by_id_and_owner(self, sid: uuid.UUID, *, user_id: uuid.UUID) -> Any:
            return SimpleNamespace(id=sid, user_id=user_id, original_filename="Ch 4 Motion.pdf")

    class _FakeArtifactsRepo:
        def __init__(self, _s: Any) -> None:
            pass

        async def list_by_owner(self, *, user_id: uuid.UUID, limit: int = 50) -> list[Any]:
            return []

    monkeypatch.setattr("app.services.document_analysis_service.SourceRecordRepository", _FakeSourcesRepo)
    monkeypatch.setattr("app.services.document_analysis_service.LearningArtifactRepository", _FakeArtifactsRepo)

    async def _fake_load_ulr(_s: Any, *, user_id: uuid.UUID, limit: int = 100) -> dict[str, Any]:
        return {str(source_id): (SimpleNamespace(id=uuid.uuid4()), ulr_doc)}

    monkeypatch.setattr("app.services.document_analysis_service.load_user_ulr_documents", _fake_load_ulr)

    svc = DocumentAnalysisService(
        session=SimpleNamespace(),  # type: ignore[arg-type]
        settings=Settings(environment="testing"),
        provider_override=_RateLimitedProvider(),
    )
    with pytest.raises(AppException) as exc_info:
        asyncio.run(svc.analyze_material_full(user_id=user_id, source_id=source_id))
    assert exc_info.value.status_code == 429
    assert exc_info.value.error_code == "AI_RATE_LIMITED"
