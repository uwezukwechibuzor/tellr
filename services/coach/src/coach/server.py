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
    playbook_content: str = ""   # raw markdown from the tenant's uploaded playbook
    playbook_version: str = "default"
    audio: Any = field(default=None)        # QueueAudioSource
    task: asyncio.Task | None = field(default=None)  # pipeline task
    on_utterance: Any = field(default=None)  # async callback(STTResult, end_wall_ms)


_active: dict[str, ActiveCall] = {}
_lock = asyncio.Lock()

# ── app ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Tellr Coach",
    version="1.0.0",
    telemetry={"logs": False, "tracing": False, "metrics": False},
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "active_calls": str(len(_active))}


@app.post("/test/inject")
async def test_inject(body: dict[str, Any]) -> dict[str, str]:
    """Dev-only: inject a fake utterance into an active call to test the tip pipeline.

    POST /test/inject  {"call_id": "...", "text": "the price is too expensive"}
    Returns immediately; the tip (if triggered) arrives via the normal Redis→gateway path.
    """
    call_id = body.get("call_id", "")
    text = body.get("text", "")
    if not call_id or not text:
        return {"error": "call_id and text required"}
    async with _lock:
        call = _active.get(call_id)
    if call is None:
        # Return list of active calls to help the caller pick the right one.
        active_ids = list(_active.keys())
        return {"error": f"call {call_id!r} not active", "active_calls": str(active_ids)}
    if call.on_utterance is None:
        return {"error": "pipeline not started yet"}

    from coach.stt import STTResult
    import time

    now_ms = int(time.time() * 1000)
    result = STTResult(
        text=text, words=[], speaker=1,
        start_ms=now_ms, end_ms=now_ms + len(text) * 60,
        is_final=True, speech_final=True, confidence=1.0,
    )
    # Add 15s to end_wall_ms so the stale-check (4s threshold) doesn't fire
    # while the LLM is generating — this endpoint is dev-only.
    asyncio.create_task(call.on_utterance(result, now_ms + 15_000))
    log.info("test_inject: fired %r on call %s", text, call_id)
    return {"status": "injected", "call_id": call_id, "text": text}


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
    playbook_content = body.get("playbook_content", "")
    playbook_version = body.get("playbook_version", "default")
    async with _lock:
        if call_id in _active:
            return {"status": "already_running"}
        _active[call_id] = ActiveCall(
            call_id=call_id,
            tenant_id=tenant_id,
            bot_id=bot_id,
            playbook_content=playbook_content,
            playbook_version=playbook_version,
        )
    log.info(
        "call registered",
        extra={"call_id": call_id, "tenant_id": tenant_id, "has_playbook": bool(playbook_content)},
    )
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

    frame_count = 0
    try:
        while True:
            msg = await websocket.receive()
            # Binary frame from Chrome extension: raw 16 kHz S16LE PCM.
            raw_bytes: bytes | None = msg.get("bytes")
            if raw_bytes:
                frame_count += 1
                if frame_count == 1 or frame_count % 50 == 0:
                    log.info("ws: frame #%d bytes=%d", frame_count, len(raw_bytes),
                             extra={"call_id": call_id})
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
    if call.playbook_content:
        playbook.system_prompt_extra = call.playbook_content
        playbook.version = call.playbook_version

        # Parse trigger rules from the uploaded markdown, then merge:
        # rules whose label is covered by the parsed set replace the defaults;
        # all other default rules are kept as fallback.
        from coach.playbook import parse_playbook_rules
        parsed = parse_playbook_rules(call.playbook_content)
        if parsed:
            parsed_labels = {r.label for r in parsed}
            kept = [r for r in playbook.rules if r.label not in parsed_labels]
            playbook.rules = kept + parsed
            log.info("playbook rules parsed from content: %d rules, labels=%s",
                     len(parsed), sorted(parsed_labels))

        log.info("playbook loaded from DB (version=%s, %d chars)", call.playbook_version, len(call.playbook_content))
    buf = TranscriptBuffer()
    engine = TriggerEngine(playbook)

    # LLM: Groq (free) → Anthropic → scripted stub
    groq_key = os.environ.get("GROQ_API_KEY", "")
    anthropic_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if groq_key:
        from coach.llm import GroqLLM
        llm = GroqLLM(api_key=groq_key)
        log.info("LLM: Groq (%s)", os.environ.get("COACH_MODEL", "openai/gpt-oss-20b"))
    elif anthropic_key:
        from coach.llm import AnthropicLLM
        llm = AnthropicLLM(
            api_key=anthropic_key,
            model=os.environ.get("COACH_MODEL", "claude-sonnet-4-6"),
            fallback_model=os.environ.get("COACH_FALLBACK_MODEL", "claude-haiku-4-5-20251001"),
        )
        log.info("LLM: Anthropic")
    else:
        log.warning("No LLM key set (GROQ_API_KEY / ANTHROPIC_API_KEY) — using scripted stub")
        llm = ScriptedLLM([
            TipResponse(show=True, tip="Demo tip — set GROQ_API_KEY for real coaching.",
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

    # STT: Groq Whisper (free) → Deepgram → silent stub
    deepgram_key = os.environ.get("DEEPGRAM_API_KEY", "")
    if groq_key:
        from coach.stt import GroqSTT
        stt = GroqSTT(api_key=groq_key)
        log.info("STT: Groq (whisper-large-v3-turbo)")
    elif deepgram_key:
        stt = DeepgramSTT(api_key=deepgram_key)
        log.info("STT: Deepgram")
    else:
        log.warning("No STT key set (GROQ_API_KEY / DEEPGRAM_API_KEY) — no transcription")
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

    # Store the on_utterance callback so /test/inject can fire fake utterances.
    call.on_utterance = on_utterance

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
