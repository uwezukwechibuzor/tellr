"""Gate M2: Pipeline — full AudioSource → STT → TranscriptBuffer integration."""
from __future__ import annotations

import asyncio

import pytest

from coach.audio import FileAudioSource
from coach.clock import FakeClock
from coach.pipeline import CallContext, Pipeline
from coach.stt import ScriptedSTT, STTResult
from coach.transcript import TranscriptBuffer
from tests.gates.m2.conftest import GOLDEN_001


@pytest.mark.asyncio
async def test_pipeline_produces_full_transcript(golden_script: list[STTResult]) -> None:
    """Full pipeline with FileAudioSource + ScriptedSTT fills the buffer."""
    clock = FakeClock()
    audio = FileAudioSource(GOLDEN_001 / "audio.pcm", clock=clock)
    stt = ScriptedSTT(golden_script)
    buf = TranscriptBuffer()
    pipeline = Pipeline(audio_source=audio, stt_provider=stt, buffer=buf, clock=clock)

    ctx = CallContext(call_id="golden-001", tenant_id="test-tenant-001")
    await pipeline.run(ctx)

    assert len(buf) == len(golden_script), (
        f"Expected {len(golden_script)} utterances in buffer, got {len(buf)}"
    )


@pytest.mark.asyncio
async def test_pipeline_texts_in_order(golden_script: list[STTResult]) -> None:
    """Utterances arrive in script order."""
    clock = FakeClock()
    audio = FileAudioSource(GOLDEN_001 / "audio.pcm", clock=clock)
    stt = ScriptedSTT(golden_script)
    buf = TranscriptBuffer()
    pipeline = Pipeline(audio_source=audio, stt_provider=stt, buffer=buf)

    await pipeline.run(CallContext(call_id="t1", tenant_id="tenant-a"))

    for expected, actual in zip(golden_script, buf.all()):
        assert actual.text == expected.text


@pytest.mark.asyncio
async def test_pipeline_only_stores_final(golden_script: list[STTResult]) -> None:
    """Non-final results from STT are not stored in the buffer."""
    from coach.stt import STTResult

    interim = STTResult(
        text="interim result",
        words=[],
        speaker=0,
        start_ms=0,
        end_ms=100,
        is_final=False,
        speech_final=False,
    )
    mixed = [interim, *golden_script]
    clock = FakeClock()
    audio = FileAudioSource(GOLDEN_001 / "audio.pcm", clock=clock)
    stt = ScriptedSTT(mixed)
    buf = TranscriptBuffer()
    pipeline = Pipeline(audio_source=audio, stt_provider=stt, buffer=buf)

    await pipeline.run(CallContext(call_id="t2", tenant_id="tenant-a"))

    assert all(r.is_final for r in buf.all()), "Buffer must only contain final results"
    assert len(buf) == len(golden_script)


@pytest.mark.asyncio
async def test_pipeline_stt_error_propagates(golden_script: list[STTResult]) -> None:
    """An exception inside STT propagates out of pipeline.run() so the supervisor can handle it."""
    from coach.stt import STTProvider

    class BrokenSTT:
        async def transcribe(self, audio):  # type: ignore[override]
            yield golden_script[0]
            raise RuntimeError("Deepgram exploded")

        async def close(self) -> None:
            pass

    clock = FakeClock()
    audio = FileAudioSource(GOLDEN_001 / "audio.pcm", clock=clock)
    buf = TranscriptBuffer()
    pipeline = Pipeline(audio_source=audio, stt_provider=BrokenSTT(), buffer=buf)  # type: ignore[arg-type]

    with pytest.raises(RuntimeError, match="Deepgram exploded"):
        await pipeline.run(CallContext(call_id="t3", tenant_id="tenant-a"))


@pytest.mark.asyncio
async def test_pipeline_cancellation_does_not_swallow_error() -> None:
    """CancelledError propagates cleanly so asyncio task groups can cancel calls."""
    from coach.stt import ScriptedSTT

    async def _run() -> None:
        clock = FakeClock()
        audio = FileAudioSource(GOLDEN_001 / "audio.pcm", clock=clock)
        stt = ScriptedSTT([])
        buf = TranscriptBuffer()
        pipeline = Pipeline(audio_source=audio, stt_provider=stt, buffer=buf)
        await pipeline.run(CallContext(call_id="t4", tenant_id="tenant-a"))

    task = asyncio.create_task(_run())
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
