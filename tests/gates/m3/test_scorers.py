"""Gate M3: Scorer functions compute correct metrics for known inputs."""
from __future__ import annotations

import pytest

from evals.scorers import (
    CallMetrics,
    Moment,
    Tip,
    aggregate,
    false_tip_rate,
    precision,
    recall,
    stale_tip_rate,
)


def _tip(tip_id: str, label: str, is_correct: bool, fired_ms: int = 0, end_ms: int = 0) -> Tip:
    return Tip(
        tip_id=tip_id,
        utterance_id="u1",
        label=label,
        text="test tip",
        fired_at_ms=fired_ms,
        utterance_end_ms=end_ms,
        is_correct=is_correct,
    )


def _moment(label: str) -> Moment:
    return Moment(utterance_index=0, label=label, speaker_role="customer")


# ── precision ──────────────────────────────────────────────────────────────────

def test_precision_all_correct() -> None:
    m = CallMetrics(tips=[_tip("t1", "objection_price", True), _tip("t2", "competitor", True)])
    assert precision(m) == 1.0


def test_precision_none_correct() -> None:
    m = CallMetrics(tips=[_tip("t1", "objection_price", False)])
    assert precision(m) == 0.0


def test_precision_mixed() -> None:
    m = CallMetrics(tips=[_tip("t1", "x", True), _tip("t2", "y", False)])
    assert precision(m) == pytest.approx(0.5)


def test_precision_no_tips_is_one() -> None:
    """Vacuously precise when no tips shown."""
    assert precision(CallMetrics()) == 1.0


# ── recall ─────────────────────────────────────────────────────────────────────

def test_recall_all_moments_hit() -> None:
    m = CallMetrics(
        tips=[_tip("t1", "objection_price", True)],
        moments=[_moment("objection_price")],
    )
    assert recall(m) == 1.0


def test_recall_no_tips_all_missed() -> None:
    m = CallMetrics(tips=[], moments=[_moment("objection_price")])
    assert recall(m) == 0.0


def test_recall_partial() -> None:
    m = CallMetrics(
        tips=[_tip("t1", "objection_price", True)],
        moments=[_moment("objection_price"), _moment("competitor")],
    )
    assert recall(m) == pytest.approx(0.5)


def test_recall_no_moments_is_one() -> None:
    assert recall(CallMetrics()) == 1.0


# ── false_tip_rate ─────────────────────────────────────────────────────────────

def test_false_tip_rate_no_false_tips() -> None:
    m = CallMetrics(
        tips=[_tip("t1", "x", True)],
        call_duration_ms=600_000,  # 10 min
    )
    assert false_tip_rate(m) == 0.0


def test_false_tip_rate_one_per_ten_min() -> None:
    m = CallMetrics(
        tips=[_tip("t1", "x", False)],
        call_duration_ms=600_000,  # 10 min → 1 false tip / 10 min
    )
    assert false_tip_rate(m) == pytest.approx(1.0)


def test_false_tip_rate_zero_duration() -> None:
    m = CallMetrics(tips=[_tip("t1", "x", False)], call_duration_ms=0)
    assert false_tip_rate(m) == 0.0


# ── stale_tip_rate ─────────────────────────────────────────────────────────────

def test_stale_tip_rate_all_fresh() -> None:
    m = CallMetrics(tips=[_tip("t1", "x", True, fired_ms=1000, end_ms=0)])
    # 1000 ms < 4000 ms threshold
    assert stale_tip_rate(m) == 0.0


def test_stale_tip_rate_all_stale() -> None:
    m = CallMetrics(tips=[_tip("t1", "x", True, fired_ms=5000, end_ms=0)])
    # 5000 ms > 4000 ms threshold
    assert stale_tip_rate(m) == 100.0


def test_stale_tip_rate_half() -> None:
    m = CallMetrics(tips=[
        _tip("t1", "x", True, fired_ms=1000, end_ms=0),   # fresh
        _tip("t2", "y", True, fired_ms=5000, end_ms=0),   # stale
    ])
    assert stale_tip_rate(m) == pytest.approx(50.0)


def test_stale_tip_rate_no_tips() -> None:
    assert stale_tip_rate(CallMetrics()) == 0.0


# ── aggregate ─────────────────────────────────────────────────────────────────

def test_aggregate_averages_across_calls() -> None:
    m1 = CallMetrics(tips=[_tip("t1", "x", True)], call_duration_ms=600_000)
    m2 = CallMetrics(tips=[_tip("t2", "y", False)], call_duration_ms=600_000)
    agg = aggregate([m1, m2])
    assert agg["precision"] == pytest.approx(0.5)
    assert agg["false_tip_rate_per_10min"] == pytest.approx(0.5)


def test_aggregate_empty_returns_defaults() -> None:
    agg = aggregate([])
    assert agg["precision"] == 1.0
    assert agg["recall"] == 1.0
    assert agg["false_tip_rate_per_10min"] == 0.0
    assert agg["stale_tip_rate_pct"] == 0.0
