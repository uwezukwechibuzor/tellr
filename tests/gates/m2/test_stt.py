"""Gate M2: STTProvider abstraction — ScriptedSTT yields correctly."""
from __future__ import annotations

import pytest

from coach.stt import STTResult, STTWord, ScriptedSTT


async def _make_audio_stream(n_chunks: int = 5):
    """Yield n dummy 100-byte audio chunks."""
    for _ in range(n_chunks):
        yield b"\x00" * 100


@pytest.mark.asyncio
async def test_scripted_stt_yields_all_utterances(golden_script: list[STTResult]) -> None:
    """ScriptedSTT emits every scripted utterance."""
    stt = ScriptedSTT(golden_script)
    results: list[STTResult] = []
    async for r in stt.transcribe(_make_audio_stream(len(golden_script))):
        results.append(r)
    assert len(results) == len(golden_script), (
        f"Expected {len(golden_script)} results, got {len(results)}"
    )


@pytest.mark.asyncio
async def test_scripted_stt_text_matches(golden_script: list[STTResult]) -> None:
    """Each yielded result has the expected text in order."""
    stt = ScriptedSTT(golden_script)
    results: list[STTResult] = []
    async for r in stt.transcribe(_make_audio_stream(10)):
        results.append(r)
    for expected, actual in zip(golden_script, results):
        assert actual.text == expected.text


@pytest.mark.asyncio
async def test_scripted_stt_speaker_field(golden_script: list[STTResult]) -> None:
    """Speaker integers are preserved from the script."""
    stt = ScriptedSTT(golden_script)
    results: list[STTResult] = []
    async for r in stt.transcribe(_make_audio_stream(10)):
        results.append(r)
    for expected, actual in zip(golden_script, results):
        assert actual.speaker == expected.speaker


@pytest.mark.asyncio
async def test_scripted_stt_is_final_field(golden_script: list[STTResult]) -> None:
    """is_final is preserved from the script."""
    stt = ScriptedSTT(golden_script)
    results: list[STTResult] = []
    async for r in stt.transcribe(_make_audio_stream(10)):
        results.append(r)
    assert all(r.is_final for r in results), "All golden_001 utterances should be final"


@pytest.mark.asyncio
async def test_scripted_stt_flushes_remaining_on_short_audio(
    golden_script: list[STTResult],
) -> None:
    """Scripted results beyond audio length are flushed after stream ends."""
    stt = ScriptedSTT(golden_script)
    # Provide fewer chunks than script entries
    results: list[STTResult] = []
    async for r in stt.transcribe(_make_audio_stream(1)):
        results.append(r)
    assert len(results) == len(golden_script), (
        "All scripted results should be flushed even when audio ends early"
    )


@pytest.mark.asyncio
async def test_scripted_stt_empty_script() -> None:
    """ScriptedSTT with empty script yields nothing."""
    stt = ScriptedSTT([])
    results: list[STTResult] = []
    async for r in stt.transcribe(_make_audio_stream(5)):
        results.append(r)
    assert results == []
