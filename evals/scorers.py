"""Eval scorers — compute quality metrics from replay results.

All functions are pure and easily unit-tested.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence


@dataclass(frozen=True)
class Tip:
    """A coaching tip produced during a call replay."""

    tip_id: str
    utterance_id: str
    label: str
    text: str
    fired_at_ms: int        # wall-clock ms since call start when tip was shown
    utterance_end_ms: int   # ms since call start when the triggering utterance ended
    is_correct: bool = False  # ground-truth label assigned by evaluator


@dataclass(frozen=True)
class Moment:
    """A labelled coaching moment from the golden dataset."""

    utterance_index: int
    label: str
    speaker_role: str


@dataclass
class CallMetrics:
    tips: list[Tip] = field(default_factory=list)
    moments: list[Moment] = field(default_factory=list)
    call_duration_ms: int = 0

    # Per-stage p95 latencies (ms), populated by replay harness
    latency_stt_ms: float | None = None
    latency_trigger_ms: float | None = None
    latency_llm_ms: float | None = None
    latency_end_to_end_ms: float | None = None


def precision(metrics: CallMetrics) -> float:
    """Fraction of shown tips that are correct (TP / (TP + FP)).

    Returns 1.0 when no tips were shown (vacuously precise).
    """
    if not metrics.tips:
        return 1.0
    correct = sum(1 for t in metrics.tips if t.is_correct)
    return correct / len(metrics.tips)


def recall(metrics: CallMetrics) -> float:
    """Fraction of labelled moments that produced a correct tip (TP / (TP + FN)).

    Returns 1.0 when there are no moments to find.
    """
    if not metrics.moments:
        return 1.0
    correct_labels = {t.label for t in metrics.tips if t.is_correct}
    hit = sum(1 for m in metrics.moments if m.label in correct_labels)
    return hit / len(metrics.moments)


def false_tip_rate(metrics: CallMetrics) -> float:
    """False tips per 10 minutes of call.

    A false tip is any tip where is_correct=False.
    """
    if metrics.call_duration_ms <= 0:
        return 0.0
    false_tips = sum(1 for t in metrics.tips if not t.is_correct)
    minutes = metrics.call_duration_ms / 60_000
    return false_tips / minutes * 10


def stale_tip_rate(metrics: CallMetrics, stale_threshold_ms: int = 4000) -> float:
    """Fraction of tips that arrived more than stale_threshold_ms after utterance end.

    Per AGENTS.md: drop tips that arrive > 4 s after the utterance ended.
    This metric tracks how often that limit is approached.
    """
    if not metrics.tips:
        return 0.0
    stale = sum(
        1 for t in metrics.tips
        if (t.fired_at_ms - t.utterance_end_ms) > stale_threshold_ms
    )
    return stale / len(metrics.tips) * 100  # percentage


def aggregate(all_metrics: Sequence[CallMetrics]) -> dict[str, float]:
    """Aggregate metrics across multiple calls."""
    if not all_metrics:
        return {
            "precision": 1.0,
            "recall": 1.0,
            "false_tip_rate_per_10min": 0.0,
            "stale_tip_rate_pct": 0.0,
        }
    n = len(all_metrics)
    return {
        "precision": sum(precision(m) for m in all_metrics) / n,
        "recall": sum(recall(m) for m in all_metrics) / n,
        "false_tip_rate_per_10min": sum(false_tip_rate(m) for m in all_metrics) / n,
        "stale_tip_rate_pct": sum(stale_tip_rate(m) for m in all_metrics) / n,
    }
