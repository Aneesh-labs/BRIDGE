"""Dynamic Gemini model discovery, qualification, ranking, and circuit-breaker registry."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from google.genai import errors as genai_errors
from google.genai import types as genai_types

from ..bridge_language.errors import ProviderError

CredentialSource = Literal["bridge_managed", "byok"]
ModelFamily = Literal["gemini", "gemma", "other"]
ModelFamilyPolicy = Literal["gemini_only", "any_compatible"]
LifecycleStatus = Literal["stable", "preview", "experimental", "deprecated"]
QualificationStatus = Literal[
    "discovered",
    "metadata_verified",
    "qualified",
    "unavailable",
    "unsupported",
    "failed_qualification",
]

_EXCLUDED_SUBSTRINGS = ("-image", "nano-banana", "imagen", "veo", "lyria", "tts", "embedding")


def classify_model_family(model_id: str) -> ModelFamily:
    """Classify model family from its identifier; never label Gemma as Gemini."""
    lower = model_id.lower()
    if "gemini" in lower:
        return "gemini"
    if "gemma" in lower:
        return "gemma"
    return "other"


def classify_lifecycle(model_id: str) -> LifecycleStatus:
    lower = model_id.lower()
    if "exp" in lower:
        return "experimental"
    if "preview" in lower:
        return "preview"
    return "stable"


@dataclass(frozen=True)
class DiscoveredModel:
    model_id: str
    display_name: str
    model_family: ModelFamily
    lifecycle_status: LifecycleStatus
    supported_actions: tuple[str, ...]
    input_token_limit: int | None
    output_token_limit: int | None
    capabilities: frozenset[str]
    qualification_status: QualificationStatus
    last_checked_at: datetime
    last_successful_test: datetime | None = None
    last_failure: str | None = None
    cooldown_until: datetime | None = None
    failure_count: int = 0
    measured_latency_ms: float | None = None


def _infer_capabilities(model_id: str, supported_actions: tuple[str, ...]) -> frozenset[str]:
    lower_id = model_id.lower()
    if any(ex in lower_id for ex in _EXCLUDED_SUBSTRINGS):
        return frozenset()
    caps: set[str] = set()
    actions_lower = {a.lower() for a in supported_actions}
    if "generatecontent" in actions_lower or "generate_content" in actions_lower:
        caps.add("reasoning")
        caps.add("structured_json")
    return frozenset(caps)


def _model_generation_priority(model_id: str) -> int:
    """Rank Gemini 4 models first while preserving existing tie-breaking for others."""
    lower = model_id.lower()
    if "gemini-4-hydrogen" in lower:
        return 0
    if "gemini-4-neon" in lower:
        return 1
    if "gemini-4-argon" in lower:
        return 2
    if "gemini-4-carbon" in lower:
        return 3
    if "gemini-4" in lower:
        return 4
    return 10


class GeminiModelRegistry:
    """Discovers, qualifies, ranks, and tracks circuit-breaker state for models."""

    def __init__(self, *, qualification_ttl_seconds: float = 300.0) -> None:
        self._models: dict[str, DiscoveredModel] = {}
        self._lock = threading.Lock()
        self._qualification_ttl = timedelta(seconds=qualification_ttl_seconds)
        self._last_discovered_at: float | None = None

    def is_fresh(self, ttl_seconds: float = 900.0) -> bool:
        with self._lock:
            if self._last_discovered_at is None or not self._models:
                return False
            return (time.monotonic() - self._last_discovered_at) < ttl_seconds

    def discover_models(self, client: Any) -> list[DiscoveredModel]:
        """Query `client.models.list()` across pages and record normalized metadata."""
        now = datetime.now(timezone.utc)
        discovered: list[DiscoveredModel] = []
        seen: set[str] = set()
        try:
            pager = client.models.list()
            for raw in pager:
                model_id = str(getattr(raw, "name", "") or "")
                if not model_id or model_id in seen:
                    continue
                seen.add(model_id)
                actions = tuple(str(a) for a in (getattr(raw, "supported_actions", None) or ()))
                caps = _infer_capabilities(model_id, actions)
                q_status: QualificationStatus = "metadata_verified" if caps else "unsupported"
                entry = DiscoveredModel(
                    model_id=model_id,
                    display_name=str(getattr(raw, "display_name", None) or model_id),
                    model_family=classify_model_family(model_id),
                    lifecycle_status=classify_lifecycle(model_id),
                    supported_actions=actions,
                    input_token_limit=getattr(raw, "input_token_limit", None),
                    output_token_limit=getattr(raw, "output_token_limit", None),
                    capabilities=caps,
                    qualification_status=q_status,
                    last_checked_at=now,
                )
                with self._lock:
                    existing = self._models.get(model_id)
                    if existing is not None and existing.qualification_status == "qualified":
                        entry = replace(
                            entry,
                            qualification_status="qualified",
                            last_successful_test=existing.last_successful_test,
                            measured_latency_ms=existing.measured_latency_ms,
                        )
                    self._models[model_id] = entry
                discovered.append(entry)
        except Exception as exc:
            raise ProviderError(
                f"Failed to discover Gemini models ({type(exc).__name__}).",
                code="BLOL-A003",
            ) from exc
        with self._lock:
            self._last_discovered_at = time.monotonic()
        return discovered

    def list_models(self) -> list[DiscoveredModel]:
        with self._lock:
            return list(self._models.values())

    def qualify_model(
        self,
        client: Any,
        model_id: str,
        *,
        force: bool = False,
    ) -> DiscoveredModel:
        """Run a minimal, harmless generation probe to verify actual model usability."""
        with self._lock:
            entry = self._models.get(model_id)
        if entry is None:
            raise ProviderError(f"Model {model_id!r} not discovered.", code="BLOL-A003")

        now = datetime.now(timezone.utc)
        if (
            not force
            and entry.qualification_status == "qualified"
            and entry.last_successful_test is not None
            and (now - entry.last_successful_test) < self._qualification_ttl
        ):
            return entry

        if "reasoning" not in entry.capabilities:
            updated = replace(entry, qualification_status="unsupported", last_checked_at=now)
            with self._lock:
                self._models[model_id] = updated
            return updated

        started = time.perf_counter()
        try:
            resp = client.models.generate_content(
                model=model_id,
                contents='Return ONLY JSON: {"ok": true}',
                config=genai_types.GenerateContentConfig(
                    response_mime_type="application/json",
                    max_output_tokens=32,
                ),
            )
            raw_text = (getattr(resp, "text", None) or "").strip()
            parsed = json.loads(raw_text)
            if not isinstance(parsed, dict):
                raise ValueError("Probe did not return JSON object")
            latency = round((time.perf_counter() - started) * 1000.0, 2)
            updated = replace(
                entry,
                qualification_status="qualified",
                last_checked_at=now,
                last_successful_test=now,
                last_failure=None,
                cooldown_until=None,
                failure_count=0,
                measured_latency_ms=latency,
            )
        except genai_errors.APIError as exc:
            code = getattr(exc, "code", None)
            if code in {401, 403}:
                raise ProviderError("Gemini authentication failed during qualification.", code="BLOL-A004") from exc
            q_stat: QualificationStatus = "unavailable" if code == 404 else "failed_qualification"
            updated = replace(
                entry,
                qualification_status=q_stat,
                last_checked_at=now,
                last_failure=f"APIError {code}",
                cooldown_until=now + timedelta(seconds=60),
                failure_count=entry.failure_count + 1,
            )
        except Exception as exc:
            updated = replace(
                entry,
                qualification_status="failed_qualification",
                last_checked_at=now,
                last_failure=type(exc).__name__,
                cooldown_until=now + timedelta(seconds=60),
                failure_count=entry.failure_count + 1,
            )

        with self._lock:
            self._models[model_id] = updated
        return updated

    def qualify_candidates(
        self,
        client: Any,
        *,
        family_policy: ModelFamilyPolicy = "gemini_only",
        max_probes: int = 3,
    ) -> list[DiscoveredModel]:
        """Qualify up to `max_probes` eligible candidates until at least one is qualified."""
        candidates = self.get_ranked_candidates(
            required_capabilities=("reasoning",),
            family_policy=family_policy,
            include_unprobed=True,
        )
        qualified: list[DiscoveredModel] = []
        probed = 0
        for cand in candidates:
            if probed >= max_probes and qualified:
                break
            res = self.qualify_model(client, cand.model_id)
            probed += 1
            if res.qualification_status == "qualified":
                qualified.append(res)
        return qualified

    def record_success(self, model_id: str, latency_ms: float) -> None:
        now = datetime.now(timezone.utc)
        with self._lock:
            entry = self._models.get(model_id)
            if entry is not None:
                self._models[model_id] = replace(
                    entry,
                    qualification_status="qualified",
                    last_successful_test=now,
                    last_failure=None,
                    cooldown_until=None,
                    failure_count=0,
                    measured_latency_ms=latency_ms,
                )

    def record_failure(
        self,
        model_id: str,
        reason: str,
        *,
        unavailable: bool = False,
        cooldown_seconds: float = 60.0,
    ) -> None:
        now = datetime.now(timezone.utc)
        with self._lock:
            entry = self._models.get(model_id)
            if entry is not None:
                self._models[model_id] = replace(
                    entry,
                    qualification_status="unavailable" if unavailable else entry.qualification_status,
                    last_failure=reason,
                    cooldown_until=now + timedelta(seconds=cooldown_seconds),
                    failure_count=entry.failure_count + 1,
                )

    def get_ranked_candidates(
        self,
        *,
        required_capabilities: tuple[str, ...],
        family_policy: ModelFamilyPolicy = "gemini_only",
        preferred_model: str | None = None,
        include_unprobed: bool = True,
    ) -> list[DiscoveredModel]:
        req = frozenset(required_capabilities)
        now = datetime.now(timezone.utc)
        with self._lock:
            models = list(self._models.values())

        if preferred_model:
            entry = next((m for m in models if m.model_id == preferred_model), None)
            if entry is None:
                raise ProviderError(
                    f"Requested model {preferred_model!r} is not in discovered models.",
                    code="BLOL-A003",
                )
            if family_policy == "gemini_only" and entry.model_family != "gemini":
                raise ProviderError(
                    f"Model {preferred_model!r} belongs to family {entry.model_family!r}, violating gemini_only policy.",
                    code="BLOL-A003",
                )
            if not req.issubset(entry.capabilities):
                raise ProviderError(
                    f"Model {preferred_model!r} lacks required capabilities: {sorted(req - entry.capabilities)}.",
                    code="BLOL-A003",
                )
            return [entry]

        allowed_statuses = (
            {"qualified", "metadata_verified", "discovered"}
            if include_unprobed
            else {"qualified"}
        )
        candidates = [
            m
            for m in models
            if m.qualification_status in allowed_statuses
            and req.issubset(m.capabilities)
            and (family_policy != "gemini_only" or m.model_family == "gemini")
            and (m.cooldown_until is None or m.cooldown_until <= now)
        ]

        qual_rank = {"qualified": 0, "metadata_verified": 1, "discovered": 2}
        life_rank = {"stable": 0, "preview": 1, "experimental": 2, "deprecated": 3}
        fam_rank = {"gemini": 0, "gemma": 1, "other": 2}

        candidates.sort(
            key=lambda m: (
                qual_rank.get(m.qualification_status, 9),
                life_rank.get(m.lifecycle_status, 9),
                fam_rank.get(m.model_family, 9),
                _model_generation_priority(m.model_id),
                m.measured_latency_ms if m.measured_latency_ms is not None else 999999.0,
                -(m.output_token_limit or 0),
                m.model_id,
            )
        )
        return candidates

    def select_model(
        self,
        *,
        required_capabilities: tuple[str, ...],
        preferred_model: str | None = None,
        family_policy: ModelFamilyPolicy = "gemini_only",
    ) -> DiscoveredModel:
        candidates = self.get_ranked_candidates(
            required_capabilities=required_capabilities,
            family_policy=family_policy,
            preferred_model=preferred_model,
        )
        if not candidates:
            raise ProviderError(
                f"No discovered model satisfies capabilities={sorted(required_capabilities)} under policy={family_policy!r}.",
                code="BLOL-A003",
            )
        return candidates[0]


_SHARED_REGISTRIES_LOCK = threading.Lock()
_SHARED_REGISTRIES: dict[str, GeminiModelRegistry] = {}


def get_shared_gemini_registry(api_key: str | None = None) -> GeminiModelRegistry:
    """Return a process-wide GeminiModelRegistry keyed by a hash of the credential."""
    key_hash = (
        hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]
        if api_key
        else "default"
    )
    with _SHARED_REGISTRIES_LOCK:
        reg = _SHARED_REGISTRIES.get(key_hash)
        if reg is None:
            reg = GeminiModelRegistry()
            _SHARED_REGISTRIES[key_hash] = reg
        return reg
