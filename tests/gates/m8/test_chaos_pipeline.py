"""Gate M8: Chaos replay — pipeline survives injected provider failures."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[3]
GOLDEN_001 = REPO_ROOT / "evals" / "datasets" / "calls" / "golden_001"


def test_chaos_py_exists() -> None:
    assert (REPO_ROOT / "evals" / "chaos.py").is_file()


def test_chaos_py_has_argparse() -> None:
    content = (REPO_ROOT / "evals" / "chaos.py").read_text()
    assert "output-dir" in content, "chaos.py must accept --output-dir for Makefile compatibility"


def test_chaos_py_has_flaky_llm() -> None:
    content = (REPO_ROOT / "evals" / "chaos.py").read_text()
    assert "FlakyLLM" in content
    assert "CircuitBreaker" in content
    assert "CircuitOpenError" in content


@pytest.mark.asyncio
async def test_chaos_call_completes_despite_llm_failures() -> None:
    """The pipeline must complete (completed=True) even when the LLM fails every 2nd call."""
    from evals.chaos import _run_chaos_call

    result = await _run_chaos_call(GOLDEN_001, fail_every_n=2)

    assert result.completed, (
        f"Chaos call did not complete. Errors: {result.errors}"
    )


def test_chaos_circuit_breaker_wired_in_chaos_llm() -> None:
    """ChaosLLM in chaos.py must reference CircuitBreaker — verify source structure."""
    content = (REPO_ROOT / "evals" / "chaos.py").read_text()
    assert "CircuitBreaker" in content, "ChaosLLM must use CircuitBreaker"
    assert "CircuitOpenError" in content, "ChaosLLM must catch CircuitOpenError"
    # circuit_open_events counter must be incremented in the ChaosLLM path
    assert "circuit_open_events" in content, (
        "chaos.py must track circuit_open_events"
    )


@pytest.mark.asyncio
async def test_chaos_no_pipeline_level_exception() -> None:
    """result.completed must be True — pipeline-level crash means result.completed=False."""
    from evals.chaos import _run_chaos_call

    result = await _run_chaos_call(GOLDEN_001, fail_every_n=3)

    assert result.completed, (
        f"Pipeline crashed at the top level. Errors: {result.errors}"
    )


@pytest.mark.asyncio
async def test_chaos_multiple_calls_all_complete() -> None:
    """Running the same call twice concurrently must both complete."""
    from evals.chaos import _run_chaos_call

    r1, r2 = await asyncio.gather(
        _run_chaos_call(GOLDEN_001, fail_every_n=2),
        _run_chaos_call(GOLDEN_001, fail_every_n=3),
    )
    assert r1.completed, f"Call 1 crashed: {r1.errors}"
    assert r2.completed, f"Call 2 crashed: {r2.errors}"


def test_chaos_result_dataclass_fields() -> None:
    """ChaosResult must have all required fields."""
    from evals.chaos import ChaosResult

    r = ChaosResult(
        call_id="test", completed=True,
        tips_produced=2, circuit_open_events=1,
    )
    assert r.call_id == "test"
    assert r.completed is True
    assert r.tips_produced == 2
    assert r.circuit_open_events == 1
    assert r.errors == []
