"""Coach FastAPI server.

Endpoints:
  GET  /health                       — liveness probe
  POST /calls/{call_id}/start        — register a call and start pipeline
  POST /calls/{call_id}/stop         — stop a call pipeline
  GET  /calls                        — list active calls
  WS   /ws/audio/{call_id}           — Recall.ai connects here and streams audio

Recall.ai real-time audio flow
(https://docs.recall.ai/docs/how-to-get-mixed-audio-real-time):
  Recall → WS /ws/audio/{call_id}
  Frame: {"event":"audio_mixed_raw.data","data":{"data":{"buffer":"<b64 pcm>"},...}}
  Encoding: 16 kHz mono S16LE PCM, 200 ms chunks.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

log = logging.getLogger(__name__)

# ── per-call state ────────────────────────────────────────────────────────────

@dataclass
class ActiveCall:
    call_id: str
    tenant_id: str
    bot_id: str
    audio: Any = field(default=None)        # QueueAudioSource
    task: asyncio.Task | None = field(default=None)  # pipeline task


_active: dict[str, ActiveCall] = {}
_lock = asyncio.Lock()

# ── app ───────────────────────────────────────────────────────────────────────

app = FastAPI(title="Tellr Coach", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "active_calls": str(len(_active))}


@app.get("/calls")
async def list_calls() -> list[dict[str, str]]:
    return [
        {"call_id": c.call_id, "tenant_id": c.tenant_id, "bot_id": c.bot_id}
        for c in _active.values()
    ]


@app.post("/calls/{call_id}/start")
async def start_call(call_id: str, body: dict[str, Any]) -> dict[str, str]:
    """Pre-register a call so the WS handler knows tenant/bot context."""
    tenant_id = body.get("tenant_id", "default")
    bot_id = body.get("bot_id", "")
    async with _lock:
        if call_id in _active:
            return {"status": "already_running"}
        _active[call_id] = ActiveCall(call_id=call_id, tenant_id=tenant_id, bot_id=bot_id)
    log.info("call registered", extra={"call_id": call_id, "tenant_id": tenant_id})
    return {"status": "registered", "call_id": call_id}


@app.post("/calls/{call_id}/stop")
async def stop_call(call_id: str) -> dict[str, str]:
    async with _lock:
        call = _active.pop(call_id, None)
    if call is None:
        return {"status": "not_found"}
    if call.audio is not None:
        await call.audio.close()
    if call.task is not None:
        call.task.cancel()
    log.info("call stopped", extra={"call_id": call_id})
    return {"status": "stopped"}


# ── WebSocket audio endpoint ──────────────────────────────────────────────────

@app.websocket("/ws/audio/{call_id}")
async def audio_ws(websocket: WebSocket, call_id: str) -> None:
    """Recall.ai connects here and streams mixed audio frames.

    If the call was pre-registered (POST /calls/{id}/start), we reuse
    the existing entry.  Otherwise we auto-create with defaults so the
    service works standalone without a prior API call.
    """
    await websocket.accept()
    log.info("ws connected", extra={"call_id": call_id})

    async with _lock:
        if call_id not in _active:
            _active[call_id] = ActiveCall(
                call_id=call_id,
                tenant_id=os.environ.get("DEFAULT_TENANT_ID", "default"),
                bot_id="",
            )
        call = _active[call_id]

    if call.audio is None:
        call.audio, call.task = await _start_pipeline(call)

    try:
        while True:
            msg = await websocket.receive()
            # Binary frame from Chrome extension: raw 16 kHz S16LE PCM.
            raw_bytes: bytes | None = msg.get("bytes")
            if raw_bytes:
                await call.audio.push_frame(raw_bytes)
                continue
            # Text/JSON frame from Recall.ai.
            text: str | None = msg.get("text")
            if text:
                try:
                    frame = json.loads(text)
                    if frame.get("event") == "audio_mixed_raw.data":
                        buf_b64 = frame["data"]["data"]["buffer"]
                        pcm = base64.b64decode(buf_b64)
                        await call.audio.push_frame(pcm)
                except Exception:
                    log.warning("ws: invalid text frame", extra={"call_id": call_id})
    except WebSocketDisconnect:
        log.info("ws disconnected", extra={"call_id": call_id})
    finally:
        await _cleanup_call(call_id)


async def _start_pipeline(call: ActiveCall) -> tuple[Any, asyncio.Task]:
    """Build and start the coaching pipeline for a call, returning (audio_source, task)."""
    from coach.audio import QueueAudioSource
    from coach.clock import RealClock
    from coach.coach import Coach
    from coach.llm import AnthropicLLM, ScriptedLLM, TipResponse
    from coach.pipeline import CallContext, Pipeline
    from coach.playbook import Playbook
    from coach.publisher import NullPublisher, RedisPublisher
    from coach.stt import DeepgramSTT, ScriptedSTT, STTResult
    from coach.transcript import TranscriptBuffer
    from coach.trigger import SpeakerRole, TriggerEngine

    audio = QueueAudioSource()
    clock = RealClock()
    playbook = Playbook.default(call.tenant_id)
    buf = TranscriptBuffer()
    engine = TriggerEngine(playbook)

    # LLM: use Anthropic if key is set, else scripted stub
    anthropic_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if anthropic_key:
        from coach.llm import AnthropicLLM
        llm = AnthropicLLM(
            api_key=anthropic_key,
            model=os.environ.get("COACH_MODEL", "claude-sonnet-4-6"),
            fallback_model=os.environ.get("COACH_FALLBACK_MODEL", "claude-haiku-4-5-20251001"),
        )
    else:
        log.warning("ANTHROPIC_API_KEY not set — using scripted stub LLM")
        llm = ScriptedLLM([
            TipResponse(show=True, tip="Demo tip — set ANTHROPIC_API_KEY for real coaching.",
                        label="objection_price", confidence=0.9, playbook_ref=None),
        ])

    # Publisher: use Redis if URL is set
    redis_url = os.environ.get("REDIS_URL", "")
    if redis_url:
        pub = RedisPublisher(redis_url=redis_url)
    else:
        log.warning("REDIS_URL not set — using NullPublisher (tips not forwarded to gateway)")
        pub = NullPublisher()

    coach = Coach(
        playbook=playbook,
        trigger_engine=engine,
        llm=llm,
        buffer=buf,
        publisher=pub,
        clock=clock,
    )

    # STT: use Deepgram if key is set
    deepgram_key = os.environ.get("DEEPGRAM_API_KEY", "")
    if deepgram_key:
        stt = DeepgramSTT(api_key=deepgram_key)
    else:
        log.warning("DEEPGRAM_API_KEY not set — no transcription")
        # Return empty iterator — pipeline runs but produces no utterances
        stt = ScriptedSTT([])

    async def on_utterance(result: STTResult, end_wall_ms: int) -> None:
        role = SpeakerRole.CUSTOMER if result.speaker == 1 else SpeakerRole.REP
        try:
            await coach.on_utterance(
                result, role,
                call_id=call.call_id,
                utterance_end_wall_ms=end_wall_ms,
            )
        except Exception:
            log.exception("coach error", extra={"call_id": call.call_id})

    pipeline = Pipeline(
        audio_source=audio,
        stt_provider=stt,
        buffer=buf,
        clock=clock,
        on_utterance=on_utterance,
    )

    ctx = CallContext(call_id=call.call_id, tenant_id=call.tenant_id)
    task = asyncio.create_task(
        _run_pipeline(pipeline, ctx, call.call_id),
        name=f"pipeline-{call.call_id}",
    )
    return audio, task


async def _run_pipeline(pipeline: Any, ctx: Any, call_id: str) -> None:
    try:
        await pipeline.run(ctx)
        log.info("pipeline finished", extra={"call_id": call_id})
    except asyncio.CancelledError:
        log.info("pipeline cancelled", extra={"call_id": call_id})
    except Exception:
        log.exception("pipeline error", extra={"call_id": call_id})


async def _cleanup_call(call_id: str) -> None:
    async with _lock:
        call = _active.pop(call_id, None)
    if call is None:
        return
    if call.audio is not None:
        await call.audio.close()
    if call.task is not None and not call.task.done():
        # Give pipeline 5 s to drain remaining audio, then cancel
        try:
            await asyncio.wait_for(call.task, timeout=5.0)
        except (TimeoutError, asyncio.CancelledError, Exception):
            call.task.cancel()
