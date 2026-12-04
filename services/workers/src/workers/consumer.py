"""WorkerConsumer — dispatches post-call jobs on a CallEndedEvent.

Each job runs concurrently via asyncio.gather. A failure in one job is
logged and recorded in the result but never stops the others.

Per AGENTS.md §8: "a crash in one call must never affect another" applies
here too — extend the same isolation principle to post-call jobs.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from workers.jobs.base import BaseJob, JobResult
from workers.jobs.scorecard import UtteranceForScore

log = logging.getLogger(__name__)


@dataclass
class CallEndedEvent:
    """Minimal post-call event dispatched from NATS `call.ended` subject."""

    call_id: str
    tenant_id: str
    ended_at: str                                       # ISO-8601
    duration_s: int
    transcript_lines: list[str] = field(default_factory=list)
    utterances_for_score: list[UtteranceForScore] = field(default_factory=list)


@dataclass
class WorkerResult:
    call_id: str
    tenant_id: str
    job_results: list[JobResult]

    @property
    def all_successful(self) -> bool:
        return all(r.success for r in self.job_results)

    @property
    def failed_jobs(self) -> list[str]:
        return [r.job_name for r in self.job_results if not r.success]


class WorkerConsumer:
    """Runs registered post-call jobs concurrently and collects results."""

    def __init__(self, jobs: list[Any]) -> None:
        self._jobs = jobs

    async def handle(self, event: CallEndedEvent) -> WorkerResult:
        """Dispatch all jobs for one call ended event.

        Each job is wrapped in a try/except so a crash in one job never
        stops the others. The exception is recorded in the JobResult.
        """
        tasks = [self._run_job_safe(job, event) for job in self._jobs]
        results: list[JobResult] = await asyncio.gather(*tasks)
        worker_result = WorkerResult(
            call_id=event.call_id,
            tenant_id=event.tenant_id,
            job_results=list(results),
        )
        if not worker_result.all_successful:
            log.error(
                "post-call jobs failed for call %s: %s",
                event.call_id,
                worker_result.failed_jobs,
            )
        return worker_result

    async def _run_job_safe(self, job: Any, event: CallEndedEvent) -> JobResult:
        try:
            return await job.run(event)
        except Exception as exc:  # noqa: BLE001
            name = getattr(job, "name", repr(job))
            log.exception("job %s raised unexpectedly for call %s", name, event.call_id)
            return JobResult(job_name=name, success=False, data={}, error=str(exc))
