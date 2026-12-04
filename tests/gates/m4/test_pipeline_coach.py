"""Gate M4: Pipeline + Coach integration on golden_001."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from coach.audio import FileAudioSource
from coach.clock import FakeClock
from coach.coach import Coach
from coach.llm import ScriptedLLM, TipResponse
from coach.pipeline import CallContext, Pipeline
from coach.playbook import Playbook
from coach.publisher import NullPublisher
from coach.stt import STTResult, STTWord, ScriptedSTT
from coach.transcript import TranscriptBuffer
from coach.trigger import SpeakerRole, TriggerEngine

REPO_ROOT = Path(__file__).parents[3]
GOLDEN_001 = REPO_ROOT / "evals" / "datasets" / "calls" / "golden_001"


def _load_script() -> list[STTResult]:
    data = json.loads((GOLDEN_001 / "script.json").read_text())
    results = []
    for u in data["utterances"]:
        words = [
            STTWord(word=w["word"], start_ms=w["start_ms"], end_ms=w["end_ms"],
                    confidence=w["confidence"], speaker=w["speaker"])
            for w in u.get("words", [])
        ]
        results.append(STTResult(
            text=u["text"], words=words, speaker=u["speaker"],
            start_ms=u["start_ms"], end_ms=u["end_ms"],
            is_final=u["is_final"], speech_final=u["speech_final"],
            confidence=u.get("confidence", 1.0),
        ))
    return results


@pytest.mark.asyncio
async def test_pipeline_with_coach_produces_tip() -> None:
    """The golden_001 pricing-objection utterance triggers a tip."""
    script = _load_script()
    expected_tip = TipResponse(
        show=True,
        tip="Acknowledge the concern and show the ROI they'll see in month one.",
        label="objection_price",
        confidence=0.92,
        playbook_ref="price-objection",
    )

    received_tips: list[TipResponse] = []
    clock = FakeClock(start=0.0)
    playbook = Playbook.default("test-tenant")
    buf = TranscriptBuffer()
    engine = TriggerEngine(playbook)
    llm = ScriptedLLM([expected_tip])
    coach = Coach(
        playbook=playbook, trigger_engine=engine, llm=llm,
        buffer=buf, publisher=NullPublisher(), clock=clock,
    )

    async def on_utterance(result: STTResult, end_wall_ms: int) -> None:
        # In golden_001, speaker=1 is the customer
        role = SpeakerRole.CUSTOMER if result.speaker == 1 else SpeakerRole.REP
        tip = await coach.on_utterance(result, role, call_id="golden-001",
                                       utterance_end_wall_ms=end_wall_ms)
        if tip is not None:
            received_tips.append(tip)

    audio = FileAudioSource(GOLDEN_001 / "audio.pcm", clock=clock)
    stt = ScriptedSTT(script)
    pipeline = Pipeline(audio_source=audio, stt_provider=stt, buffer=buf,
                        clock=clock, on_utterance=on_utterance)

    await pipeline.run(CallContext(call_id="golden-001", tenant_id="test-tenant"))

    assert len(received_tips) >= 1, "Expected at least one tip from the pricing objection"
    assert received_tips[0].label == "objection_price"


@pytest.mark.asyncio
async def test_pipeline_coach_error_does_not_stop_pipeline() -> None:
    """A crash in the coach callback must not stop the pipeline."""
    script = _load_script()
    call_count = 0

    async def broken_callback(result: STTResult, end_wall_ms: int) -> None:
        nonlocal call_count
        call_count += 1
        raise RuntimeError("coach exploded")

    clock = FakeClock(start=0.0)
    buf = TranscriptBuffer()
    audio = FileAudioSource(GOLDEN_001 / "audio.pcm", clock=clock)
    stt = ScriptedSTT(script)
    pipeline = Pipeline(audio_source=audio, stt_provider=stt, buffer=buf,
                        clock=clock, on_utterance=broken_callback)

    await pipeline.run(CallContext(call_id="golden-001", tenant_id="test-tenant"))

    # Pipeline completed: all utterances in buffer despite callback crashes
    assert len(buf) == sum(1 for u in script if u.is_final)
    assert call_count > 0


@pytest.mark.asyncio
async def test_pipeline_no_coach_callback_still_works() -> None:
    """Pipeline without on_utterance behaves exactly as before (M2 compatibility)."""
    script = _load_script()
    clock = FakeClock(start=0.0)
    buf = TranscriptBuffer()
    audio = FileAudioSource(GOLDEN_001 / "audio.pcm", clock=clock)
    stt = ScriptedSTT(script)
    pipeline = Pipeline(audio_source=audio, stt_provider=stt, buffer=buf, clock=clock)
    await pipeline.run(CallContext(call_id="golden-001", tenant_id="test-tenant"))
    assert len(buf) == sum(1 for u in script if u.is_final)
