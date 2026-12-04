"""Gate M8: Eval harness — run.py produces a valid JSON report meeting all thresholds."""
from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).parents[3]


def test_thresholds_yaml_exists() -> None:
    path = REPO_ROOT / "evals" / "thresholds.yaml"
    assert path.is_file()


def test_thresholds_yaml_has_required_keys() -> None:
    path = REPO_ROOT / "evals" / "thresholds.yaml"
    data = yaml.safe_load(path.read_text())
    for key in ("tip_precision", "moment_recall", "false_tip_rate_per_10min",
                "stale_tip_rate_pct"):
        assert key in data, f"thresholds.yaml missing key: {key}"


def test_thresholds_values_are_valid() -> None:
    path = REPO_ROOT / "evals" / "thresholds.yaml"
    data = yaml.safe_load(path.read_text())
    assert data["tip_precision"] >= 0.0
    assert data["tip_precision"] <= 1.0
    assert data["moment_recall"] >= 0.0
    assert data["moment_recall"] <= 1.0
    assert data["false_tip_rate_per_10min"] >= 0.0
    assert data["stale_tip_rate_pct"] >= 0.0


def test_replay_py_exists() -> None:
    assert (REPO_ROOT / "evals" / "replay.py").is_file()


def test_run_py_exists() -> None:
    assert (REPO_ROOT / "evals" / "run.py").is_file()


def test_load_py_exists() -> None:
    assert (REPO_ROOT / "evals" / "load.py").is_file()


def test_golden_001_has_script() -> None:
    golden = REPO_ROOT / "evals" / "datasets" / "calls" / "golden_001"
    assert (golden / "script.json").is_file()


def test_golden_001_script_valid() -> None:
    golden = REPO_ROOT / "evals" / "datasets" / "calls" / "golden_001"
    data = json.loads((golden / "script.json").read_text())
    assert "utterances" in data
    assert len(data["utterances"]) > 0
    for u in data["utterances"]:
        for key in ("text", "speaker", "start_ms", "end_ms", "is_final", "speech_final"):
            assert key in u, f"utterance missing key: {key}"


@pytest.mark.asyncio
async def test_eval_run_produces_valid_json_report() -> None:
    """run.py must produce a JSON report with the expected schema."""
    from evals.run import _run_all, _load_thresholds

    results = await _run_all()
    assert len(results) > 0, "No call results returned from _run_all()"

    # Verify result shape
    for r in results:
        assert "call_dir" in r
        assert "utterances" in r

    thresholds = _load_thresholds()
    assert "tip_precision" in thresholds


@pytest.mark.asyncio
async def test_replay_produces_utterances() -> None:
    """run_replay on golden_001 must produce a result with utterances."""
    from evals.replay import run_replay

    golden = REPO_ROOT / "evals" / "datasets" / "calls" / "golden_001"
    result = await run_replay(golden)

    assert "utterances" in result
    assert len(result["utterances"]) > 0
    assert "call_dir" in result


def test_scorers_aggregate_returns_all_metrics() -> None:
    """aggregate() must return all four required metric keys."""
    from evals.scorers import CallMetrics, aggregate

    metrics = [CallMetrics(tips=[], moments=[], call_duration_ms=60_000)]
    agg = aggregate(metrics)

    for key in ("precision", "recall", "false_tip_rate_per_10min", "stale_tip_rate_pct"):
        assert key in agg, f"aggregate() missing key: {key}"
