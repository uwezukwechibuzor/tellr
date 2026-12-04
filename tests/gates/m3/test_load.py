"""Gate M3: Load test — N concurrent replays complete without errors."""
from __future__ import annotations

import asyncio

import pytest
import yaml

from evals.load import _percentile, _run_load
from tests.gates.m3.conftest import REPO_ROOT, GOLDEN_001


@pytest.mark.asyncio
async def test_load_n3_concurrent_all_succeed() -> None:
    """3 concurrent replays all complete successfully."""
    results = await _run_load([GOLDEN_001], n=3)
    assert len(results) == 3
    for r in results:
        assert r["utterance_count"] > 0, "Each concurrent replay must produce utterances"


@pytest.mark.asyncio
async def test_load_n3_runs_are_independent() -> None:
    """Each concurrent replay gets its own isolated buffer (no shared state)."""
    results = await _run_load([GOLDEN_001], n=3)
    counts = [r["utterance_count"] for r in results]
    # All should have the same utterance count (same script)
    assert len(set(counts)) == 1, f"Unexpected utterance counts across runs: {counts}"


@pytest.mark.asyncio
async def test_load_elapsed_ms_recorded() -> None:
    """Each replay result includes elapsed_ms."""
    results = await _run_load([GOLDEN_001], n=3)
    for r in results:
        assert "elapsed_ms" in r
        assert r["elapsed_ms"] >= 0


def test_percentile_p50() -> None:
    values = [10.0, 20.0, 30.0, 40.0, 50.0]
    assert _percentile(values, 50) == pytest.approx(30.0)


def test_percentile_p95() -> None:
    values = list(range(1, 101))  # 1..100
    p95 = _percentile([float(v) for v in values], 95)
    assert p95 == pytest.approx(95.0)


def test_percentile_empty() -> None:
    assert _percentile([], 95) == 0.0


def test_thresholds_yaml_parseable() -> None:
    """thresholds.yaml must parse and contain required fields."""
    thresholds = yaml.safe_load((REPO_ROOT / "evals" / "thresholds.yaml").read_text())
    required = ["tip_precision", "moment_recall", "false_tip_rate_per_10min",
                "stale_tip_rate_pct", "latency_ms"]
    for key in required:
        assert key in thresholds, f"Missing threshold key: {key}"
    latency = thresholds["latency_ms"]
    for stage in ["stt_final", "end_to_end"]:
        assert stage in latency, f"Missing latency stage: {stage}"


@pytest.mark.asyncio
async def test_load_p95_within_budget() -> None:
    """p95 replay latency must stay within the end_to_end budget from thresholds.yaml.

    With ScriptedSTT + FakeClock, replays are near-instantaneous so this
    is effectively a correctness test of the framework overhead.
    """
    thresholds = yaml.safe_load((REPO_ROOT / "evals" / "thresholds.yaml").read_text())
    budget_ms = thresholds["latency_ms"]["end_to_end"]

    results = await _run_load([GOLDEN_001], n=10)
    latencies = [r["elapsed_ms"] for r in results]
    p95 = _percentile(latencies, 95)
    assert p95 <= budget_ms, (
        f"p95 replay latency {p95:.1f}ms exceeds budget {budget_ms}ms"
    )
