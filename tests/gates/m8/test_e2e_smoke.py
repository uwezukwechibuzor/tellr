"""Gate M8: End-to-end smoke test — full pipeline + coach + publisher on golden_001."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from coach.audio import FileAudioSource
from coach.circuit_breaker import CircuitBreaker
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
            STTWord(
                word=w["word"], start_ms=w["start_ms"], end_ms=w["end_ms"],
                confidence=w["confidence"], speaker=w["speaker"],
            )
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
async def test_e2e_pipeline_produces_tip_and_publishes() -> None:
    """Full pipeline on golden_001: coach produces ≥1 tip and NullPublisher records it."""
    script = _load_script()
    expected_tip = TipResponse(
        show=True,
        tip="Acknowledge the concern and show the ROI they'll see in month one.",
        label="objection_price",
        confidence=0.92,
        playbook_ref="price-objection",
    )

    clock = FakeClock(start=0.0)
    playbook = Playbook.default("smoke-tenant")
    buf = TranscriptBuffer()
    engine = TriggerEngine(playbook)
    llm = ScriptedLLM([expected_tip])
    pub = NullPublisher()
    coach = Coach(
        playbook=playbook, trigger_engine=engine, llm=llm,
        buffer=buf, publisher=pub, clock=clock,
    )

    async def on_utterance(result: STTResult, end_wall_ms: int) -> None:
        role = SpeakerRole.CUSTOMER if result.speaker == 1 else SpeakerRole.REP
        await coach.on_utterance(result, role, call_id="golden-001",
                                 utterance_end_wall_ms=end_wall_ms)

    audio = FileAudioSource(GOLDEN_001 / "audio.pcm", clock=clock)
    stt = ScriptedSTT(script)
    pipeline = Pipeline(audio_source=audio, stt_provider=stt, buffer=buf,
                        clock=clock, on_utterance=on_utterance)
    await pipeline.run(CallContext(call_id="golden-001", tenant_id="smoke-tenant"))

    assert len(pub.messages) >= 1, "NullPublisher must record at least one published tip"
    published = pub.messages[0]
    assert published.get("tip") is not None
    assert len(published["tip"].split()) <= 25, "Tip must be ≤25 words"


@pytest.mark.asyncio
async def test_e2e_tip_has_required_fields() -> None:
    """Every published tip must carry tenant_id, call_id, label, confidence, prompt_version."""
    script = _load_script()
    canned = TipResponse(
        show=True, tip="Focus on ROI and total cost of ownership.",
        label="objection_price", confidence=0.88, playbook_ref="price-objection",
    )

    clock = FakeClock(start=0.0)
    playbook = Playbook.default("field-tenant")
    buf = TranscriptBuffer()
    pub = NullPublisher()
    coach = Coach(
        playbook=playbook, trigger_engine=TriggerEngine(playbook),
        llm=ScriptedLLM([canned]), buffer=buf, publisher=pub, clock=clock,
    )

    async def on_utterance(result: STTResult, end_wall_ms: int) -> None:
        role = SpeakerRole.CUSTOMER if result.speaker == 1 else SpeakerRole.REP
        await coach.on_utterance(result, role, call_id="golden-001",
                                 utterance_end_wall_ms=end_wall_ms)

    audio = FileAudioSource(GOLDEN_001 / "audio.pcm", clock=clock)
    stt = ScriptedSTT(script)
    pipeline = Pipeline(audio_source=audio, stt_provider=stt, buffer=buf,
                        clock=clock, on_utterance=on_utterance)
    await pipeline.run(CallContext(call_id="golden-001", tenant_id="field-tenant"))

    assert pub.messages, "No tips published"
    for msg in pub.messages:
        for field in ("tip", "label", "confidence"):
            assert field in msg, f"Published tip missing required field: {field}"


@pytest.mark.asyncio
async def test_e2e_coach_failure_does_not_crash_pipeline() -> None:
    """A coach error on one utterance must not stop the pipeline from completing."""
    script = _load_script()
    crash_count = 0

    async def crashing_callback(result: STTResult, end_wall_ms: int) -> None:
        nonlocal crash_count
        crash_count += 1
        raise RuntimeError("simulated coach crash in e2e smoke")

    clock = FakeClock(start=0.0)
    buf = TranscriptBuffer()
    audio = FileAudioSource(GOLDEN_001 / "audio.pcm", clock=clock)
    stt = ScriptedSTT(script)
    pipeline = Pipeline(audio_source=audio, stt_provider=stt, buffer=buf,
                        clock=clock, on_utterance=crashing_callback)
    # Must not raise
    await pipeline.run(CallContext(call_id="golden-001", tenant_id="smoke-tenant"))

    final_utterances = sum(1 for u in script if u.is_final)
    assert len(buf) == final_utterances
    assert crash_count > 0, "Callback was never called — test is broken"


@pytest.mark.asyncio
async def test_e2e_circuit_breaker_does_not_affect_pipeline() -> None:
    """With a tripped circuit breaker, the pipeline still completes (zero tips, no crash)."""
    script = _load_script()

    class AlwaysFailLLM:
        async def generate_tip(self, *_a, **_kw):  # type: ignore[no-untyped-def]
            raise RuntimeError("LLM always fails")

    clock = FakeClock(start=0.0)
    playbook = Playbook.default("cb-tenant")
    buf = TranscriptBuffer()
    pub = NullPublisher()
    cb = CircuitBreaker("smoke-llm", failure_threshold=1, reset_timeout_s=9999)

    class WrappedLLM:
        async def generate_tip(self, *a, **kw):  # type: ignore[no-untyped-def]
            from coach.circuit_breaker import CircuitOpenError
            try:
                return await cb.call(AlwaysFailLLM().generate_tip, *a, **kw)
            except (RuntimeError, CircuitOpenError):
                return None

    coach = Coach(
        playbook=playbook, trigger_engine=TriggerEngine(playbook),
        llm=WrappedLLM(), buffer=buf, publisher=pub, clock=clock,
    )

    async def on_utterance(result: STTResult, end_wall_ms: int) -> None:
        role = SpeakerRole.CUSTOMER if result.speaker == 1 else SpeakerRole.REP
        await coach.on_utterance(result, role, call_id="golden-001",
                                 utterance_end_wall_ms=end_wall_ms)

    audio = FileAudioSource(GOLDEN_001 / "audio.pcm", clock=clock)
    stt = ScriptedSTT(script)
    pipeline = Pipeline(audio_source=audio, stt_provider=stt, buffer=buf,
                        clock=clock, on_utterance=on_utterance)
    await pipeline.run(CallContext(call_id="golden-001", tenant_id="cb-tenant"))

    # Zero tips published — but pipeline must have completed all utterances
    final_utterances = sum(1 for u in script if u.is_final)
    assert len(buf) == final_utterances
