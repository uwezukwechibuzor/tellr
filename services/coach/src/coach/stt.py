"""STT (Speech-to-Text) provider abstractions.

The pipeline must not know which STTProvider it has — always program
against the STTProvider Protocol.

Ref: Deepgram streaming WebSocket API — https://developers.deepgram.com/reference/streaming
     Python SDK v7 (Fern-generated): deepgram.listen.v1.connect()
     Groq audio transcription — https://console.groq.com/docs/speech-text
"""
from __future__ import annotations

import asyncio
import io
import logging
import struct
import wave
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


class GroqSTT:
    """Groq Whisper batch-transcription STT (free tier).

    Ref: https://console.groq.com/docs/speech-text
    Buffers BUFFER_SECONDS of 16 kHz mono S16LE PCM into an in-memory WAV
    and POSTs it to Groq's transcription endpoint.  Speaker diarization is
    not available on Groq Whisper, so speaker is always set to 1 (CUSTOMER)
    — the trigger engine only acts on customer speech anyway.
    """

    SAMPLE_RATE = 16000
    CHANNELS = 1
    SAMPLE_WIDTH = 2  # S16LE bytes per sample
    BUFFER_SECONDS = 3.0
    MIN_ENERGY_RMS = 50  # skip frames that are almost silent

    def __init__(self, api_key: str, model: str = "whisper-large-v3-turbo") -> None:
        self._api_key = api_key
        self._model = model

    @staticmethod
    def _make_wav(pcm: bytes) -> bytes:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(pcm)
        return buf.getvalue()

    @staticmethod
    def _rms(pcm: bytes) -> float:
        n = len(pcm) // 2
        if n == 0:
            return 0.0
        samples = struct.unpack_from(f"<{n}h", pcm)
        return (sum(s * s for s in samples) / n) ** 0.5

    async def _transcribe_chunk(self, client: object, pcm: bytes, t_ms: int) -> STTResult | None:
        if self._rms(pcm) < self.MIN_ENERGY_RMS:
            return None
        wav = self._make_wav(pcm)
        duration_ms = int(len(pcm) / (self.SAMPLE_RATE * self.CHANNELS * self.SAMPLE_WIDTH) * 1000)
        try:
            result = await client.audio.transcriptions.create(  # type: ignore[attr-defined]
                model=self._model,
                file=("audio.wav", wav, "audio/wav"),
                language="en",
            )
            text = (result.text or "").strip()
            if not text:
                return None
            return STTResult(
                text=text,
                words=[],
                speaker=1,
                start_ms=t_ms,
                end_ms=t_ms + duration_ms,
                is_final=True,
                speech_final=True,
                confidence=1.0,
            )
        except Exception as exc:
            log.warning("GroqSTT transcription error: %s", exc)
            return None

    async def transcribe(
        self,
        audio: AsyncGenerator[bytes, None],
    ) -> AsyncGenerator[STTResult, None]:
        from groq import AsyncGroq  # lazy import

        client = AsyncGroq(api_key=self._api_key)
        chunk_bytes = int(self.SAMPLE_RATE * self.CHANNELS * self.SAMPLE_WIDTH * self.BUFFER_SECONDS)
        min_flush_bytes = int(self.SAMPLE_RATE * self.CHANNELS * self.SAMPLE_WIDTH * 0.5)
        buffer = bytearray()
        t_ms = 0

        async for frame in audio:
            buffer.extend(frame)
            while len(buffer) >= chunk_bytes:
                pcm = bytes(buffer[:chunk_bytes])
                del buffer[:chunk_bytes]
                result = await self._transcribe_chunk(client, pcm, t_ms)
                dur = int(chunk_bytes / (self.SAMPLE_RATE * self.CHANNELS * self.SAMPLE_WIDTH) * 1000)
                t_ms += dur
                if result is not None:
                    yield result

        if len(buffer) >= min_flush_bytes:
            pcm = bytes(buffer)
            result = await self._transcribe_chunk(client, pcm, t_ms)
            if result is not None:
                yield result

    async def close(self) -> None:
        pass
