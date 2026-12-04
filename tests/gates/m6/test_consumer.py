"""Gate M6: WorkerConsumer — job dispatch, isolation, result aggregation."""
from __future__ import annotations

import pytest

from workers.consumer import CallEndedEvent, WorkerConsumer, WorkerResult
from workers.jobs.base import JobResult
from workers.jobs.scorecard import ScorecardJob, SpeakerRole, UtteranceForScore
from workers.jobs.embeddings import EmbeddingsJob, ConstantEmbeddingFn, NullEmbeddingStore
from workers.jobs.summary import SummaryJob, ScriptedSummaryLLM, SummaryResult


def _event(**kwargs) -> CallEndedEvent:
    return CallEndedEvent(
        call_id=kwargs.get("call_id", "c1"),
        tenant_id=kwargs.get("tenant_id", "t1"),
        ended_at="2024-01-15T10:00:00Z",
        duration_s=kwargs.get("duration_s", 1800),
        transcript_lines=kwargs.get("transcript_lines", [
            "Rep: Hello.",
            "Customer: Hi, can you tell me about pricing?",
        ]),
        utterances_for_score=kwargs.get("utterances_for_score", [
            UtteranceForScore("Hello.", SpeakerRole.REP, 0, 1000),
            UtteranceForScore("Hi, can you tell me about pricing?", SpeakerRole.CUSTOMER, 1500, 4000),
        ]),
    )


class AlwaysSuccessJob:
    name = "always_success"

    async def run(self, event: CallEndedEvent) -> JobResult:
        return JobResult(job_name=self.name, success=True, data={"call_id": event.call_id})


class AlwaysFailJob:
    name = "always_fail"

    async def run(self, event: CallEndedEvent) -> JobResult:
        return JobResult(job_name=self.name, success=False, data={}, error="intentional failure")


class RaisesJob:
    name = "raises"

    async def run(self, event: CallEndedEvent) -> JobResult:
        raise RuntimeError("job exploded unexpectedly")


# ── Basic dispatch ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_consumer_dispatches_jobs() -> None:
    consumer = WorkerConsumer([AlwaysSuccessJob()])
    result = await consumer.handle(_event())
    assert len(result.job_results) == 1
    assert result.job_results[0].job_name == "always_success"
    assert result.job_results[0].success


@pytest.mark.asyncio
async def test_consumer_all_successful() -> None:
    consumer = WorkerConsumer([AlwaysSuccessJob(), AlwaysSuccessJob()])
    result = await consumer.handle(_event())
    assert result.all_successful


# ── Isolation ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_consumer_one_failure_does_not_stop_others() -> None:
    consumer = WorkerConsumer([AlwaysSuccessJob(), AlwaysFailJob(), AlwaysSuccessJob()])
    result = await consumer.handle(_event())
    assert len(result.job_results) == 3
    successes = [r for r in result.job_results if r.success]
    failures = [r for r in result.job_results if not r.success]
    assert len(successes) == 2
    assert len(failures) == 1


@pytest.mark.asyncio
async def test_consumer_unhandled_exception_becomes_job_result() -> None:
    consumer = WorkerConsumer([RaisesJob(), AlwaysSuccessJob()])
    result = await consumer.handle(_event())
    assert len(result.job_results) == 2
    raises_result = next(r for r in result.job_results if r.job_name == "raises")
    assert not raises_result.success
    assert "job exploded" in raises_result.error


@pytest.mark.asyncio
async def test_consumer_failed_jobs_list() -> None:
    consumer = WorkerConsumer([AlwaysSuccessJob(), AlwaysFailJob()])
    result = await consumer.handle(_event())
    assert "always_fail" in result.failed_jobs
    assert "always_success" not in result.failed_jobs


# ── Result metadata ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_consumer_result_has_call_and_tenant_id() -> None:
    consumer = WorkerConsumer([AlwaysSuccessJob()])
    event = _event(call_id="call-99", tenant_id="tenant-42")
    result = await consumer.handle(event)
    assert result.call_id == "call-99"
    assert result.tenant_id == "tenant-42"


@pytest.mark.asyncio
async def test_consumer_no_jobs() -> None:
    consumer = WorkerConsumer([])
    result = await consumer.handle(_event())
    assert result.all_successful
    assert result.job_results == []


# ── Integration: real jobs ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_consumer_with_scorecard_job() -> None:
    consumer = WorkerConsumer([ScorecardJob()])
    result = await consumer.handle(_event())
    assert result.all_successful
    scorecard_result = next(r for r in result.job_results if r.job_name == "scorecard")
    assert "talk_ratio_rep" in scorecard_result.data


@pytest.mark.asyncio
async def test_consumer_with_summary_job() -> None:
    canned = SummaryResult(
        summary="Short call about pricing.",
        next_steps=["Send ROI doc"],
        topics_covered=["pricing"],
    )
    summary_job = SummaryJob(ScriptedSummaryLLM([canned]))
    consumer = WorkerConsumer([summary_job])
    result = await consumer.handle(_event())
    assert result.all_successful
    summary_result = next(r for r in result.job_results if r.job_name == "summary")
    assert "summary" in summary_result.data


@pytest.mark.asyncio
async def test_consumer_with_embeddings_job() -> None:
    store = NullEmbeddingStore()
    embeddings_job = EmbeddingsJob(ConstantEmbeddingFn(dims=128), store)
    consumer = WorkerConsumer([embeddings_job])
    event = _event(transcript_lines=["Hello world", "How are you"])
    result = await consumer.handle(event)
    assert result.all_successful
    emb_result = next(r for r in result.job_results if r.job_name == "embeddings")
    assert emb_result.data["chunks_stored"] >= 1
    assert len(store.records) >= 1
    assert store.records[0].tenant_id == "t1"
