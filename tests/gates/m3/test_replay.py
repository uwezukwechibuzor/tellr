"""Gate M3: Replay harness runs a golden call end-to-end correctly."""
from __future__ import annotations

import asyncio
import json

import pytest

from evals.replay import run_replay
from tests.gates.m3.conftest import GOLDEN_001


@pytest.mark.asyncio
async def test_replay_produces_utterances() -> None:
    """Replay of golden_001 fills the transcript buffer."""
    result = await run_replay(GOLDEN_001)
    assert result["utterance_count"] > 0, "Expected at least one utterance from replay"


@pytest.mark.asyncio
async def test_replay_utterance_count_matches_script() -> None:
    """Buffer should contain exactly as many utterances as the script has final entries."""
    script = json.loads((GOLDEN_001 / "script.json").read_text())
    expected = sum(1 for u in script["utterances"] if u["is_final"])
    result = await run_replay(GOLDEN_001)
    assert result["utterance_count"] == expected, (
        f"Expected {expected} utterances, got {result['utterance_count']}"
    )


@pytest.mark.asyncio
async def test_replay_text_order_preserved() -> None:
    """Utterance texts arrive in script order."""
    script = json.loads((GOLDEN_001 / "script.json").read_text())
    expected_texts = [u["text"] for u in script["utterances"] if u["is_final"]]
    result = await run_replay(GOLDEN_001)
    actual_texts = [u["text"] for u in result["utterances"]]
    assert actual_texts == expected_texts


@pytest.mark.asyncio
async def test_replay_speaker_labels_preserved() -> None:
    """Speaker integers are preserved from the script."""
    script = json.loads((GOLDEN_001 / "script.json").read_text())
    expected_speakers = [u["speaker"] for u in script["utterances"] if u["is_final"]]
    result = await run_replay(GOLDEN_001)
    actual_speakers = [u["speaker"] for u in result["utterances"]]
    assert actual_speakers == expected_speakers


@pytest.mark.asyncio
async def test_replay_returns_elapsed_ms() -> None:
    """Replay result includes a non-negative elapsed_ms field."""
    result = await run_replay(GOLDEN_001)
    assert "elapsed_ms" in result
    assert result["elapsed_ms"] >= 0


@pytest.mark.asyncio
async def test_replay_returns_call_metadata() -> None:
    """Replay result includes call_id and tenant_id from the script."""
    script = json.loads((GOLDEN_001 / "script.json").read_text())
    result = await run_replay(GOLDEN_001)
    assert result["call_id"] == script["call_id"]
    assert result["tenant_id"] == script["tenant_id"]


@pytest.mark.asyncio
async def test_replay_concurrent_runs_isolated() -> None:
    """Two concurrent replays of the same call do not share state."""
    r1, r2 = await asyncio.gather(run_replay(GOLDEN_001), run_replay(GOLDEN_001))
    assert r1["utterance_count"] == r2["utterance_count"]
    # Each replay must produce independent results (not shared buffer)
    assert r1 is not r2
