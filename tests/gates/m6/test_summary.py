"""Gate M6: Summary job — produces structured output via ScriptedSummaryLLM."""
from __future__ import annotations

import pytest

from workers.jobs.summary import ScriptedSummaryLLM, SummaryJob, SummaryResult
from workers.consumer import CallEndedEvent


def _event(**kwargs) -> CallEndedEvent:
    return CallEndedEvent(
        call_id=kwargs.get("call_id", "c1"),
        tenant_id=kwargs.get("tenant_id", "t1"),
        ended_at="2024-01-15T10:00:00Z",
        duration_s=kwargs.get("duration_s", 1800),
        transcript_lines=kwargs.get("transcript_lines", [
            "Rep: Hello, thanks for joining today.",
            "Customer: Sure, I want to discuss pricing.",
            "Rep: Our standard plan is $500/month.",
            "Customer: That seems expensive. What do you get?",
        ]),
    )


def _canned_summary() -> SummaryResult:
    return SummaryResult(
        summary="A 30-minute discovery call. The prospect expressed price sensitivity but showed buying interest.",
        next_steps=["Send pricing comparison deck", "Schedule technical demo for next Tuesday"],
        topics_covered=["pricing", "features", "timeline"],
        prompt_version="summary_v1",
        model="claude-sonnet-4-6",
    )


# ── ScriptedSummaryLLM ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_scripted_llm_returns_first_response() -> None:
    llm = ScriptedSummaryLLM([_canned_summary()])
    result = await llm.generate_summary(["Hello world"])
    assert result.summary == _canned_summary().summary


@pytest.mark.asyncio
async def test_scripted_llm_sequence() -> None:
    r1 = SummaryResult("Summary A", ["Step A"], ["topic-a"])
    r2 = SummaryResult("Summary B", ["Step B"], ["topic-b"])
    llm = ScriptedSummaryLLM([r1, r2])
    out1 = await llm.generate_summary([])
    out2 = await llm.generate_summary([])
    assert out1.summary == "Summary A"
    assert out2.summary == "Summary B"


@pytest.mark.asyncio
async def test_scripted_llm_exhausted_returns_fallback() -> None:
    llm = ScriptedSummaryLLM([])
    result = await llm.generate_summary([])
    assert result.summary == "No scripted response available."
    assert result.next_steps == []


# ── SummaryJob ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_summary_job_success() -> None:
    llm = ScriptedSummaryLLM([_canned_summary()])
    job = SummaryJob(llm)
    event = _event()
    result = await job.run(event)
    assert result.success
    assert result.job_name == "summary"
    assert "summary" in result.data
    assert isinstance(result.data["next_steps"], list)
    assert len(result.data["next_steps"]) >= 1


@pytest.mark.asyncio
async def test_summary_job_includes_topics() -> None:
    llm = ScriptedSummaryLLM([_canned_summary()])
    job = SummaryJob(llm)
    result = await job.run(_event())
    assert "topics_covered" in result.data
    assert "pricing" in result.data["topics_covered"]


@pytest.mark.asyncio
async def test_summary_job_includes_prompt_version() -> None:
    llm = ScriptedSummaryLLM([_canned_summary()])
    job = SummaryJob(llm)
    result = await job.run(_event())
    assert result.data.get("prompt_version") == "summary_v1"


@pytest.mark.asyncio
async def test_summary_job_llm_failure_returns_error_result() -> None:
    class BrokenLLM:
        async def generate_summary(self, transcript: list[str]) -> SummaryResult:
            raise RuntimeError("API down")

    job = SummaryJob(BrokenLLM())
    result = await job.run(_event())
    assert not result.success
    assert result.error is not None
    assert "API down" in result.error


# ── Prompt file exists ─────────────────────────────────────────────────────

def test_summary_prompt_file_exists() -> None:
    from pathlib import Path
    prompt_path = Path(__file__).parents[3] / "services" / "workers" / "prompts" / "summary_v1.md"
    assert prompt_path.is_file(), f"summary_v1.md not found at {prompt_path}"
    content = prompt_path.read_text()
    assert "emit_summary" in content, "summary_v1.md must reference emit_summary tool"
    assert len(content) > 100, "summary_v1.md seems too short"
