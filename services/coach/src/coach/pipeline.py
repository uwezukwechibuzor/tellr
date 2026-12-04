"""Coach pipeline: AudioSource → STT → TranscriptBuffer.

One Pipeline instance per call.  Crashes in one call never affect
another — each call must be wrapped in its own asyncio TaskGroup by
the supervisor.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from coach.audio import AudioSource
from coach.clock import Clock, RealClock
from coach.stt import STTProvider
from coach.transcript import TranscriptBuffer

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class CallContext:
    call_id: str
    tenant_id: str


class Pipeline:
    """Runs the audio → STT → buffer chain for one call."""

    def __init__(
        self,
        audio_source: AudioSource,
        stt_provider: STTProvider,
        buffer: TranscriptBuffer,
        clock: Clock | None = None,
    ) -> None:
        self._audio = audio_source
        self._stt = stt_provider
        self._buffer = buffer
        self._clock = clock or RealClock()

    async def run(self, ctx: CallContext) -> None:
        """Run until the audio source is exhausted or cancelled."""
        try:
            async for result in self._stt.transcribe(self._audio.stream()):
                self._buffer.add(result)
                log.debug(
                    "utterance",
                    extra={
                        "call_id": ctx.call_id,
                        "tenant_id": ctx.tenant_id,
                        "speaker": result.speaker,
                        "is_final": result.is_final,
                        "text_len": len(result.text),
                    },
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Pipeline error", extra={"call_id": ctx.call_id})
            raise
        finally:
            await self._audio.close()
            await self._stt.close()
