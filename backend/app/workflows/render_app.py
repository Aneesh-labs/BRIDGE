"""Render Workflows Python SDK entrypoint (runs in dedicated Render Workflow service)."""

from __future__ import annotations

import uuid
from typing import Any

from ..core.config import get_settings
from ..db.session import DatabaseManager
from ..services.map_reduce_analysis import MapReduceJobRunner

try:
    from render import FlowContext, TaskContext, Workflows  # type: ignore[import-not-found]
    RENDER_SDK_AVAILABLE = True
except ImportError:
    RENDER_SDK_AVAILABLE = False
    FlowContext = Any  # type: ignore[misc,assignment]
    TaskContext = Any  # type: ignore[misc,assignment]
    Workflows = None  # type: ignore[assignment]


async def execute_analysis_job_task(job_id: str, user_id: str) -> dict[str, Any]:
    """Isolated task executing durable Map-Reduce job using PostgreSQL checkpointing."""
    settings = get_settings()
    db = DatabaseManager(settings)
    try:
        runner = MapReduceJobRunner(session_factory=db.session_factory, settings=settings)
        await runner.run_job(job_id=uuid.UUID(job_id), user_id=uuid.UUID(user_id))
        return {"job_id": job_id, "status": "finished"}
    finally:
        await db.dispose()


if RENDER_SDK_AVAILABLE and Workflows is not None:
    workflows_app = Workflows()

    @workflows_app.task
    async def run_bridge_analysis_task(ctx: TaskContext, job_id: str, user_id: str) -> dict[str, Any]:
        return await execute_analysis_job_task(job_id, user_id)

    @workflows_app.flow
    async def bridge_analysis_flow(ctx: FlowContext, job_id: str, user_id: str) -> dict[str, Any]:
        # Sequential checkpointed FlowContext invocation per Render Python SDK semantics
        return await ctx.invoke(run_bridge_analysis_task, job_id, user_id)
else:
    workflows_app = None


if __name__ == "__main__" and workflows_app is not None:
    workflows_app.start()
