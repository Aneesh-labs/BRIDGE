"""Request-level performance instrumentation for AI, document, and DB operations."""

from __future__ import annotations

import logging
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Iterator

logger = logging.getLogger("bridge.perf")


@dataclass
class PerformanceTrace:
    """Structured timing, token, and LLM-call trace for a single backend workflow."""

    operation: str
    request_id: str | None = None
    provider: str | None = None
    model_id: str | None = None
    cache_hit: bool = False

    extraction_ms: float = 0.0
    segmentation_ms: float = 0.0
    section_detection_ms: float = 0.0
    retrieval_ms: float = 0.0
    validation_ms: float = 0.0
    db_ms: float = 0.0

    llm_calls: int = 0
    per_call_latencies_ms: list[float] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    retries: int = 0
    fallbacks: int = 0
    output_bytes: int = 0

    _started_at: float = field(default_factory=time.perf_counter, repr=False)
    _finished_ms: float | None = field(default=None, repr=False)

    @contextmanager
    def measure(self, stage: str) -> Iterator[None]:
        """Measure elapsed milliseconds and add to the named stage attribute."""
        t0 = time.perf_counter()
        try:
            yield
        finally:
            elapsed = (time.perf_counter() - t0) * 1000.0
            attr = f"{stage}_ms"
            if hasattr(self, attr):
                setattr(self, attr, round(getattr(self, attr) + elapsed, 2))

    def record_llm_call(
        self,
        *,
        duration_ms: float,
        model_id: str | None = None,
        provider: str | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        retries: int = 0,
        fallback_used: bool = False,
    ) -> None:
        self.llm_calls += 1
        self.per_call_latencies_ms.append(round(duration_ms, 2))
        if model_id:
            self.model_id = model_id
        if provider:
            self.provider = provider
        if input_tokens is not None:
            self.input_tokens += input_tokens
        if output_tokens is not None:
            self.output_tokens += output_tokens
        self.retries += retries
        if fallback_used:
            self.fallbacks += 1

    def finish(self, output_bytes: int = 0) -> float:
        if output_bytes:
            self.output_bytes = output_bytes
        self._finished_ms = round((time.perf_counter() - self._started_at) * 1000.0, 2)
        return self._finished_ms

    @property
    def total_ms(self) -> float:
        if self._finished_ms is not None:
            return self._finished_ms
        return round((time.perf_counter() - self._started_at) * 1000.0, 2)

    def to_dict(self) -> dict[str, Any]:
        return {
            "operation": self.operation,
            "request_id": self.request_id,
            "cache_hit": self.cache_hit,
            "total_ms": self.total_ms,
            "extraction_ms": self.extraction_ms,
            "segmentation_ms": self.segmentation_ms,
            "section_detection_ms": self.section_detection_ms,
            "retrieval_ms": self.retrieval_ms,
            "validation_ms": self.validation_ms,
            "db_ms": self.db_ms,
            "llm_calls": self.llm_calls,
            "provider": self.provider,
            "model_id": self.model_id,
            "per_call_latencies_ms": list(self.per_call_latencies_ms),
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "retries": self.retries,
            "fallbacks": self.fallbacks,
            "output_bytes": self.output_bytes,
        }

    def log_summary(self) -> None:
        logger.info(
            "perf op=%s req=%s total_ms=%.1f llm_calls=%d model=%s in_tok=%d out_tok=%d cache=%s db_ms=%.1f",
            self.operation,
            self.request_id or "-",
            self.total_ms,
            self.llm_calls,
            self.model_id or "-",
            self.input_tokens,
            self.output_tokens,
            self.cache_hit,
            self.db_ms,
        )
