"""Gate M2: AudioSource abstraction — FileAudioSource streams correctly."""
from __future__ import annotations

import pytest

from coach.audio import FileAudioSource, _CHUNK_BYTES
from coach.clock import FakeClock
from tests.gates.m2.conftest import GOLDEN_001


@pytest.mark.asyncio
async def test_file_audio_source_yields_chunks() -> None:
    """FileAudioSource yields non-empty byte chunks."""
    clock = FakeClock()
    src = FileAudioSource(GOLDEN_001 / "audio.pcm", clock=clock)
    chunks: list[bytes] = []
    async for chunk in src.stream():
        chunks.append(chunk)
    assert len(chunks) > 0, "Expected at least one chunk from audio file"
    assert all(isinstance(c, bytes) for c in chunks)


@pytest.mark.asyncio
async def test_file_audio_source_total_bytes() -> None:
    """Total bytes yielded equals the file size."""
    path = GOLDEN_001 / "audio.pcm"
    expected = path.stat().st_size
    clock = FakeClock()
    src = FileAudioSource(path, clock=clock)
    total = 0
    async for chunk in src.stream():
        total += len(chunk)
    assert total == expected, f"Expected {expected} bytes, got {total}"


@pytest.mark.asyncio
async def test_file_audio_source_chunk_size() -> None:
    """All full chunks are exactly _CHUNK_BYTES; last chunk may be smaller."""
    path = GOLDEN_001 / "audio.pcm"
    clock = FakeClock()
    src = FileAudioSource(path, clock=clock)
    chunks: list[bytes] = []
    async for chunk in src.stream():
        chunks.append(chunk)
    for c in chunks[:-1]:
        assert len(c) == _CHUNK_BYTES, f"Mid-stream chunk has unexpected size {len(c)}"
    if chunks:
        assert 0 < len(chunks[-1]) <= _CHUNK_BYTES


@pytest.mark.asyncio
async def test_file_audio_source_advances_fake_clock() -> None:
    """FakeClock advances by 0.1 s per chunk (100 ms audio windows)."""
    path = GOLDEN_001 / "audio.pcm"
    clock = FakeClock(start=0.0)
    src = FileAudioSource(path, clock=clock)
    chunk_count = 0
    async for _ in src.stream():
        chunk_count += 1
    expected_time = chunk_count * 0.1
    assert abs(clock.now() - expected_time) < 1e-9, (
        f"Clock should be {expected_time:.3f} s after {chunk_count} chunks, got {clock.now():.3f}"
    )


@pytest.mark.asyncio
async def test_file_audio_source_close_stops_stream() -> None:
    """close() stops the stream before the file is fully read."""
    path = GOLDEN_001 / "audio.pcm"
    clock = FakeClock()
    src = FileAudioSource(path, clock=clock)
    chunks: list[bytes] = []
    async for chunk in src.stream():
        chunks.append(chunk)
        if len(chunks) == 2:
            await src.close()
    # We closed after 2 chunks, so we should have at most 2 (loop checks _closed at top)
    assert len(chunks) <= 3, "Stream should stop soon after close()"
