"""AudioSource abstractions for the coach pipeline.

The pipeline must not know which AudioSource it has — always program
against the AudioSource Protocol.

Ref: Recall.ai real-time audio output — https://docs.recall.ai/docs/bot-overview
     (audio_mixed_raw.data / audio_separate_raw.data via WebSocket)
"""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import AsyncGenerator, Protocol, runtime_checkable

from coach.clock import Clock, RealClock

log = logging.getLogger(__name__)

# 100 ms of 16 kHz mono 16-bit PCM
_CHUNK_BYTES = 3200


@runtime_checkable
class AudioSource(Protocol):
    """Protocol for all audio sources — pipeline must not know the implementation."""

    def stream(self) -> AsyncGenerator[bytes, None]: ...

    async def close(self) -> None: ...


class FileAudioSource:
    """Streams raw PCM audio from a file — used in tests and replay.

    Expects 16 kHz, mono, 16-bit little-endian PCM (linear16).
    Yields 100 ms chunks (3 200 bytes) and sleeps between chunks to
    simulate real-time playback.  Pass a FakeClock in tests for
    instant playback without wall-clock waits.
    """

    def __init__(self, path: str | Path, clock: Clock | None = None) -> None:
        self._path = Path(path)
        self._clock = clock or RealClock()
        self._closed = False

    async def stream(self) -> AsyncGenerator[bytes, None]:
        with self._path.open("rb") as fh:
            while not self._closed:
                chunk = fh.read(_CHUNK_BYTES)
                if not chunk:
                    break
                yield chunk
                await self._clock.sleep(0.1)

    async def close(self) -> None:
        self._closed = True


class QueueAudioSource:
    """AudioSource backed by an asyncio.Queue, fed by an external producer.

    Used in the Recall.ai v1 integration: Recall.ai connects to OUR WebSocket
    server and pushes PCM frames.  The WS handler calls `push_frame()`; the
    pipeline drains via `stream()`.

    Sending `None` (or calling `close()`) signals end-of-stream.
    """

    def __init__(self) -> None:
        self._queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._closed = False

    async def push_frame(self, data: bytes) -> None:
        if not self._closed:
            await self._queue.put(data)

    async def stream(self) -> AsyncGenerator[bytes, None]:
        while True:
            frame = await self._queue.get()
            if frame is None:
                break
            yield frame

    async def close(self) -> None:
        self._closed = True
        await self._queue.put(None)


class RecallAudioSource:
    """Streams real-time audio from a Recall.ai bot via WebSocket.

    Ref: https://docs.recall.ai/docs/bot-overview
    Audio events: audio_mixed_raw.data (all participants mixed),
    or audio_separate_raw.data (per-participant).

    Auth: query-param token supplied at construction time.
    Keep-alive: pings sent every 30 s to prevent idle timeout.
    """

    _PING_INTERVAL_S = 30.0

    def __init__(
        self,
        ws_url: str,
        token: str,
        clock: Clock | None = None,
    ) -> None:
        self._ws_url = ws_url
        self._token = token
        self._clock = clock or RealClock()
        self._ws: object | None = None
        self._closed = False

    async def stream(self) -> AsyncGenerator[bytes, None]:
        # Import here so the rest of the codebase doesn't need websockets installed
        import websockets  # type: ignore[import]

        url = f"{self._ws_url}?token={self._token}"
        async with websockets.connect(url) as ws:
            self._ws = ws
            ping_task = asyncio.create_task(self._keepalive(ws))
            try:
                async for raw in ws:
                    if self._closed:
                        break
                    try:
                        msg = json.loads(raw) if isinstance(raw, (str, bytes)) else {}
                        if msg.get("type") == "audio_mixed_raw.data":
                            # Payload is base64-encoded PCM; decode and yield
                            import base64

                            yield base64.b64decode(msg["data"])
                    except Exception:
                        log.debug("Skipping unparseable Recall audio frame")
            finally:
                ping_task.cancel()

    async def _keepalive(self, ws: object) -> None:
        while not self._closed:
            await self._clock.sleep(self._PING_INTERVAL_S)
            try:
                await ws.ping()  # type: ignore[attr-defined]
            except Exception:
                break

    async def close(self) -> None:
        self._closed = True
        if self._ws is not None:
            try:
                await self._ws.close()  # type: ignore[attr-defined]
            except Exception:
                pass
