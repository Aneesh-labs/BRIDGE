"""Durable workflow contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class WorkflowDispatchResult:
    backend: Literal["inline_async", "render_workflows"]
    dispatched: bool
    workflow_run_id: str | None = None
    message: str = ""
