"""Temporal worker (ADR-0001: self-hosted in dev, Cloud-compatible in prod).

Workflows are deliberately thin: ingestion progress, SLA timers and approval
waits are represented here; the API also runs ingestion inline as a fallback
when no Temporal server is reachable (dev without Docker). Business truth
stays in Postgres — Temporal holds execution state only.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import IngestionJob
from app.db.session import get_session_factory, init_db

log = logging.getLogger("temporal-worker")

try:
    from temporalio import activity, workflow

    @activity.defn
    async def mark_ingestion_running(job_id: str) -> None:
        factory = get_session_factory()
        async with factory() as db:
            job = (await db.execute(select(IngestionJob).where(IngestionJob.id == job_id))).scalar_one_or_none()
            if job:
                job.status = "RUNNING"
                job.attempts += 1
                await db.commit()

    @activity.defn
    async def mark_ingestion_done(job_id: str) -> None:
        factory = get_session_factory()
        async with factory() as db:
            job = (await db.execute(select(IngestionJob).where(IngestionJob.id == job_id))).scalar_one_or_none()
            if job:
                job.status = "SUCCEEDED"
                await db.commit()

    @workflow.defn
    class IngestionWorkflow:
        @workflow.run
        async def run(self, job_id: str) -> str:
            await workflow.execute_activity(mark_ingestion_running, job_id,
                                            start_to_close_timeout=timedelta(seconds=30))
            await workflow.execute_activity(mark_ingestion_done, job_id,
                                            start_to_close_timeout=timedelta(seconds=30))
            return "done"

    @workflow.defn
    class ApprovalWaitWorkflow:
        """Durable human-wait for HIGH-risk tool approvals (TOOL §6.3)."""

        def __init__(self):
            self.decision: str | None = None

        @workflow.signal
        async def decide(self, decision: str) -> None:
            self.decision = decision

        @workflow.query
        def current_decision(self) -> str | None:
            return self.decision

        @workflow.run
        async def run(self, timeout_hours: float = 24.0) -> str:
            try:
                await workflow.wait_condition(lambda: self.decision is not None,
                                              timeout=timedelta(hours=timeout_hours))
                return self.decision or "TIMEOUT"
            except Exception:
                return "TIMEOUT"

    WORKFLOWS = [IngestionWorkflow, ApprovalWaitWorkflow]
    ACTIVITIES = [mark_ingestion_running, mark_ingestion_done]
except Exception as exc:  # pragma: no cover - temporalio optional at import time
    log.warning("temporalio unavailable: %s", exc)
    WORKFLOWS, ACTIVITIES = [], []


async def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    await init_db()
    if not settings.temporal_target:
        log.warning("TEMPORAL_TARGET not set — worker idle. Set it to temporal:7233 (compose) or a Temporal Cloud endpoint.")
        await asyncio.sleep(3600)
        return
    from temporalio.client import Client
    from temporalio.worker import Worker

    client = await Client.connect(settings.temporal_target, namespace=settings.temporal_namespace)
    worker = Worker(client, task_queue="support-platform", workflows=WORKFLOWS, activities=ACTIVITIES)
    log.info("Temporal worker polling task queue 'support-platform' @ %s", settings.temporal_target)
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
