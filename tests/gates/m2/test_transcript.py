"""Gate M2: TranscriptBuffer stores and retrieves utterances correctly."""
from __future__ import annotations

import pytest

from coach.stt import STTResult, STTWord
from coach.transcript import TranscriptBuffer


def _make_result(
    text: str,
    start_ms: int,
    end_ms: int,
    speaker: int = 0,
    is_final: bool = True,
) -> STTResult:
    return STTResult(
        text=text,
        words=[],
        speaker=speaker,
        start_ms=start_ms,
        end_ms=end_ms,
        is_final=is_final,
        speech_final=is_final,
    )


def test_buffer_stores_final_utterances() -> None:
    buf = TranscriptBuffer()
    buf.add(_make_result("hello", 0, 1000))
    buf.add(_make_result("world", 1100, 2000))
    assert len(buf) == 2


def test_buffer_ignores_non_final() -> None:
    buf = TranscriptBuffer()
    buf.add(_make_result("interim", 0, 500, is_final=False))
    buf.add(_make_result("final", 600, 1200, is_final=True))
    assert len(buf) == 1
    assert buf.all()[0].text == "final"


def test_buffer_get_window_returns_recent() -> None:
    buf = TranscriptBuffer()
    # Add utterances spanning 0–200 s
    buf.add(_make_result("old", 0, 1000))
    buf.add(_make_result("old2", 50_000, 51_000))
    buf.add(_make_result("recent", 180_000, 182_000))
    buf.add(_make_result("latest", 190_000, 192_000))

    window = buf.get_window(seconds=90.0)
    texts = {r.text for r in window}
    assert "latest" in texts
    assert "recent" in texts
    # 180 s utterance ends at 192_000 ms; cutoff = 192_000 - 90_000 = 102_000 ms
    # "old2" ends at 51_000 ms < 102_000 → not in window
    assert "old2" not in texts
    assert "old" not in texts


def test_buffer_get_window_full_when_all_recent() -> None:
    buf = TranscriptBuffer()
    buf.add(_make_result("a", 0, 1000))
    buf.add(_make_result("b", 1100, 2000))
    window = buf.get_window(seconds=90.0)
    assert len(window) == 2


def test_buffer_all_returns_copy() -> None:
    buf = TranscriptBuffer()
    buf.add(_make_result("x", 0, 500))
    snapshot = buf.all()
    snapshot.clear()
    assert len(buf) == 1  # original unaffected


def test_buffer_clear() -> None:
    buf = TranscriptBuffer()
    buf.add(_make_result("a", 0, 500))
    buf.clear()
    assert len(buf) == 0


def test_buffer_per_instance_isolation() -> None:
    """Two buffers do not share state (separate call contexts)."""
    buf_a = TranscriptBuffer()
    buf_b = TranscriptBuffer()
    buf_a.add(_make_result("tenant A utterance", 0, 1000))
    assert len(buf_b) == 0
