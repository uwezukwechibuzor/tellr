"""Coach pipeline: AudioSource → STT → TranscriptBuffer [→ on_utterance callback].

One Pipeline instance per call.  Crashes in one call never affect
another — each call must be wrapped in its own asyncio TaskGroup by
the supervisor.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from coach.audio import AudioSource
from coach.clock import Clock, RealClock
from coach.stt import STTProvider, STTResult
from coach.transcript import TranscriptBuffer

log = logging.getLogger(__name__)

# Callback type: receives (result, utterance_end_wall_ms) after each final utterance
OnUtteranceFn = Callable[[STTResult, int], Awaitable[None]]


@dataclass(frozen=True)
class CallContext:
    call_id: str
    tenant_id: str


class Pipeline:
    """Runs the audio → STT → buffer chain for one call.

    If on_utterance is provided, it is called with each final STTResult and
    the wall-clock time (ms since epoch) of when the utterance ended.
    Exceptions from on_utterance are logged but do not stop the pipeline —
    coaching failures must never break the call.
    """

    def __init__(
        self,
        audio_source: AudioSource,
        stt_provider: STTProvider,
        buffer: TranscriptBuffer,
        clock: Clock | None = None,
        on_utterance: OnUtteranceFn | None = None,
    ) -> None:
        self._audio = audio_source
        self._stt = stt_provider
        self._buffer = buffer
        self._clock = clock or RealClock()
        self._on_utterance = on_utterance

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
                if result.is_final and self._on_utterance is not None:
                    end_wall_ms = int(self._clock.now() * 1000)
                    try:
                        await self._on_utterance(result, end_wall_ms)
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        log.exception(
                            "on_utterance callback error (coaching failure, call continues)",
                            extra={"call_id": ctx.call_id},
                        )
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Pipeline error", extra={"call_id": ctx.call_id})
            raise
        finally:
            await self._audio.close()
            await self._stt.close()
