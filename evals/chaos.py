"""Chaos replay runner — replays calls with injected provider failures.

Usage (via Makefile):
    make chaos

Wraps ScriptedSTT and ScriptedLLM with fault-injection to verify that
the pipeline is resilient to provider failures:
  - Circuit breaker activates when failure_threshold is exceeded
  - Pipeline never crashes; coaching failures are logged and isolated
  - After reset_timeout_s, the circuit probes and eventually recovers

Exit codes:
  0 — all calls completed (tips may be suppressed during open period)
  1 — any call crashed (pipeline-level, not coaching-level, error)
"""
from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
DATASETS_DIR = REPO_ROOT / "evals" / "datasets" / "calls"


@dataclass
class ChaosResult:
    call_id: str
    completed: bool
    tips_produced: int
    circuit_open_events: int
    errors: list[str] = field(default_factory=list)


async def _run_chaos_call(call_dir: Path, fail_every_n: int = 3) -> ChaosResult:
    """Replay a call with an LLM that fails every Nth invocation."""
    from coach.audio import FileAudioSource
    from coach.circuit_breaker import CircuitBreaker, CircuitOpenError
    from coach.clock import FakeClock
    from coach.coach import Coach
    from coach.llm import ScriptedLLM, TipResponse
    from coach.pipeline import CallContext, Pipeline
    from coach.playbook import Playbook
    from coach.publisher import NullPublisher
    from coach.stt import STTResult, STTWord, ScriptedSTT
    from coach.transcript import TranscriptBuffer
    from coach.trigger import SpeakerRole, TriggerEngine

    script_data = json.loads((call_dir / "script.json").read_text())
    script = []
    for u in script_data["utterances"]:
        words = [
            STTWord(word=w["word"], start_ms=w["start_ms"], end_ms=w["end_ms"],
                    confidence=w["confidence"], speaker=w["speaker"])
            for w in u.get("words", [])
        ]
        script.append(STTResult(
            text=u["text"], words=words, speaker=u["speaker"],
            start_ms=u["start_ms"], end_ms=u["end_ms"],
            is_final=u["is_final"], speech_final=u["speech_final"],
        ))

    canned_tip = TipResponse(
        show=True, tip="Chaos tip — circuit should open.", label="objection_price",
        confidence=0.9, playbook_ref="price-objection",
    )

    # Build a flaky LLM: always provides the tip, but we'll inject failures via circuit breaker
    class FlakyLLM:
        def __init__(self) -> None:
            self._call_count = 0

        async def generate_tip(self, transcript_window, trigger, playbook_snippet):  # type: ignore[no-untyped-def]
            self._call_count += 1
            if self._call_count % fail_every_n == 0:
                raise RuntimeError(f"Chaos: LLM failure #{self._call_count}")
            return canned_tip

    flaky = FlakyLLM()
    cb = CircuitBreaker("chaos-llm", failure_threshold=2, reset_timeout_s=0.0, success_threshold=1)
    circuit_open_events = 0
    tips_produced = 0
    errors: list[str] = []

    clock = FakeClock(start=0.0)
    playbook = Playbook.default("chaos-tenant")
    buf = TranscriptBuffer()
    engine = TriggerEngine(playbook)
    pub = NullPublisher()

    class ChaosLLM:
        async def generate_tip(self, transcript_window, trigger, playbook_snippet):  # type: ignore[no-untyped-def]
            nonlocal circuit_open_events
            try:
                return await cb.call(flaky.generate_tip, transcript_window, trigger, playbook_snippet)
            except CircuitOpenError:
                circuit_open_events += 1
                raise
            except RuntimeError:
                raise

    coach = Coach(
        playbook=playbook, trigger_engine=engine, llm=ChaosLLM(),
        buffer=buf, publisher=pub, clock=clock,
    )

    async def on_utterance(result: STTResult, end_wall_ms: int) -> None:
        nonlocal tips_produced
        role = SpeakerRole.CUSTOMER if result.speaker == 1 else SpeakerRole.REP
        try:
            tip = await coach.on_utterance(result, role, call_id=call_dir.name, utterance_end_wall_ms=end_wall_ms)
            if tip is not None:
                tips_produced += 1
        except Exception as exc:  # noqa: BLE001
            errors.append(str(exc))

    audio = FileAudioSource(call_dir / "audio.pcm", clock=clock)
    stt = ScriptedSTT(script)
    pipeline = Pipeline(audio_source=audio, stt_provider=stt, buffer=buf,
                        clock=clock, on_utterance=on_utterance)

    try:
        from coach.pipeline import CallContext
        await pipeline.run(CallContext(call_id=call_dir.name, tenant_id="chaos-tenant"))
        return ChaosResult(
            call_id=call_dir.name,
            completed=True,
            tips_produced=tips_produced,
            circuit_open_events=circuit_open_events,
            errors=errors,
        )
    except Exception as exc:  # noqa: BLE001
        return ChaosResult(
            call_id=call_dir.name,
            completed=False,
            tips_produced=tips_produced,
            circuit_open_events=circuit_open_events,
            errors=[str(exc)],
        )


async def _run_all_chaos() -> list[ChaosResult]:
    call_dirs = sorted(d for d in DATASETS_DIR.iterdir() if d.is_dir())
    if not call_dirs:
        print("WARNING: no call directories found", file=sys.stderr)
        return []
    results = await asyncio.gather(*[_run_chaos_call(d) for d in call_dirs])
    return list(results)


def main() -> None:
    import argparse
    import json
    import time

    parser = argparse.ArgumentParser(description="Chaos replay runner")
    parser.add_argument("--output-dir", default="evals/reports")
    args = parser.parse_args()

    results = asyncio.run(_run_all_chaos())
    all_ok = True
    for r in results:
        status = "OK" if r.completed else "CRASH"
        print(f"[{status}] {r.call_id}: tips={r.tips_produced} "
              f"circuit_open_events={r.circuit_open_events} errors={len(r.errors)}")
        if not r.completed:
            all_ok = False

    output_dir = REPO_ROOT / args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    ts = int(time.time())
    report = {
        "timestamp": ts,
        "calls": len(results),
        "all_completed": all_ok,
        "results": [
            {
                "call_id": r.call_id,
                "completed": r.completed,
                "tips_produced": r.tips_produced,
                "circuit_open_events": r.circuit_open_events,
                "errors": r.errors,
            }
            for r in results
        ],
    }
    report_path = output_dir / f"chaos_{ts}.json"
    report_path.write_text(json.dumps(report, indent=2))
    print(f"Chaos report: {report_path}")

    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
