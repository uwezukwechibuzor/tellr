"""STT (Speech-to-Text) provider abstractions.

The pipeline must not know which STTProvider it has — always program
against the STTProvider Protocol.

Ref: Deepgram streaming WebSocket API — https://developers.deepgram.com/reference/streaming
     Python SDK v7 (Fern-generated): deepgram.listen.v1.connect()
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import AsyncGenerator, Protocol, Sequence, runtime_checkable

log = logging.getLogger(__name__)


@dataclass
class STTWord:
    word: str
    start_ms: int
    end_ms: int
    confidence: float
    speaker: int = 0


@dataclass
class STTResult:
    """A single transcription result emitted by an STT provider."""

    text: str
    words: list[STTWord]
    speaker: int
    start_ms: int
    end_ms: int
    is_final: bool
    speech_final: bool
    confidence: float = 1.0


@runtime_checkable
class STTProvider(Protocol):
    """Protocol for all STT providers — pipeline must not know the implementation."""

    def transcribe(
        self,
        audio: AsyncGenerator[bytes, None],
    ) -> AsyncGenerator[STTResult, None]: ...

    async def close(self) -> None: ...


class ScriptedSTT:
    """Returns pre-scripted utterances in order — deterministic tests and replay.

    One STTResult is emitted for each audio chunk received; remaining
    scripted results are flushed after the stream ends.
    """

    def __init__(self, script: Sequence[STTResult]) -> None:
        self._script = list(script)

    async def transcribe(
        self,
        audio: AsyncGenerator[bytes, None],
    ) -> AsyncGenerator[STTResult, None]:
        idx = 0
        async for _ in audio:
            if idx < len(self._script):
                yield self._script[idx]
                idx += 1
        while idx < len(self._script):
            yield self._script[idx]
            idx += 1

    async def close(self) -> None:
        pass


class DeepgramSTT:
    """Deepgram live-streaming STT with speaker diarization.

    Ref: https://developers.deepgram.com/reference/streaming
    SDK: deepgram-sdk v7 (Fern-generated) — deepgram.listen.v1.connect()

    Uses linear16 encoding, 16 kHz mono, diarize_model=latest so each
    word carries a `speaker` integer (0-indexed).  Results are streamed
    via an asyncio.Queue bridging the SDK callbacks to the async generator.
    """

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    async def transcribe(
        self,
        audio: AsyncGenerator[bytes, None],
    ) -> AsyncGenerator[STTResult, None]:
        from deepgram import DeepgramClient  # type: ignore[import]
        from deepgram.listen.v1.types import ListenV1Results, ListenV1UtteranceEnd  # type: ignore[import]

        client = DeepgramClient(self._api_key)
        queue: asyncio.Queue[STTResult | None] = asyncio.Queue()

        async def _feed(socket: object) -> None:
            async for chunk in audio:
                await socket.send_media(chunk)  # type: ignore[attr-defined]
            await socket.send_finalize()  # type: ignore[attr-defined]

        # connect() is an async context manager (deepgram SDK v7)
        async with client.listen.v1.connect(  # type: ignore[attr-defined]
            model="nova-3",
            encoding="linear16",
            sample_rate=16000,
            channels=1,
            diarize_model="latest",
            punctuate=True,
            smart_format=True,
            interim_results=True,
            utterance_end_ms=1000,
            endpointing=300,
        ) as socket:
            feed_task = asyncio.create_task(_feed(socket))
            try:
                async for msg in socket:
                    if isinstance(msg, ListenV1Results):
                        alt = msg.channel.alternatives[0] if msg.channel.alternatives else None
                        if alt is None or not alt.transcript:
                            continue
                        words = [
                            STTWord(
                                word=w.word,
                                start_ms=int(w.start * 1000),
                                end_ms=int(w.end * 1000),
                                confidence=w.confidence,
                                speaker=w.speaker if w.speaker is not None else 0,
                            )
                            for w in (alt.words or [])
                        ]
                        speaker = words[0].speaker if words else 0
                        start_ms = int(msg.start * 1000)
                        end_ms = start_ms + int(msg.duration * 1000)
                        yield STTResult(
                            text=alt.transcript,
                            words=words,
                            speaker=speaker,
                            start_ms=start_ms,
                            end_ms=end_ms,
                            is_final=bool(msg.is_final),
                            speech_final=bool(msg.speech_final),
                            confidence=alt.confidence,
                        )
            finally:
                feed_task.cancel()

    async def close(self) -> None:
        pass
