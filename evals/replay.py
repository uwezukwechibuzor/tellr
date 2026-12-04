"""Replay a golden call through the full pipeline.

Usage (via Makefile):
    make replay CALL=evals/datasets/calls/golden_001

The replay harness:
1. Loads audio.pcm (FileAudioSource) and script.json (ScriptedSTT).
2. Runs the Pipeline with a FakeClock so the replay finishes instantly.
3. Records per-utterance timing and writes a JSON report to evals/reports/.

No real API keys needed — the pipeline uses ScriptedSTT from the dataset.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent


def _load_script(call_dir: Path) -> list[dict]:  # type: ignore[type-arg]
    return json.loads((call_dir / "script.json").read_text())["utterances"]


async def run_replay(call_dir: Path) -> dict:  # type: ignore[type-arg]
    from coach.audio import FileAudioSource
    from coach.clock import FakeClock
    from coach.pipeline import CallContext, Pipeline
    from coach.stt import STTResult, STTWord, ScriptedSTT
    from coach.transcript import TranscriptBuffer

    script_data = _load_script(call_dir)
    meta = json.loads((call_dir / "script.json").read_text())
    call_id = meta.get("call_id", call_dir.name)
    tenant_id = meta.get("tenant_id", "eval-tenant")

    # Build ScriptedSTT results from dataset
    scripted: list[STTResult] = []
    for u in script_data:
        words = [
            STTWord(
                word=w["word"],
                start_ms=w["start_ms"],
                end_ms=w["end_ms"],
                confidence=w["confidence"],
                speaker=w["speaker"],
            )
            for w in u.get("words", [])
        ]
        scripted.append(STTResult(
            text=u["text"],
            words=words,
            speaker=u["speaker"],
            start_ms=u["start_ms"],
            end_ms=u["end_ms"],
            is_final=u["is_final"],
            speech_final=u["speech_final"],
            confidence=u.get("confidence", 1.0),
        ))

    clock = FakeClock()
    audio = FileAudioSource(call_dir / "audio.pcm", clock=clock)
    stt = ScriptedSTT(scripted)
    buf = TranscriptBuffer()

    t0 = time.monotonic()
    pipeline = Pipeline(audio_source=audio, stt_provider=stt, buffer=buf, clock=clock)
    await pipeline.run(CallContext(call_id=call_id, tenant_id=tenant_id))
    elapsed_ms = (time.monotonic() - t0) * 1000

    utterances = buf.all()
    return {
        "call_id": call_id,
        "tenant_id": tenant_id,
        "call_dir": str(call_dir),
        "utterance_count": len(utterances),
        "elapsed_ms": round(elapsed_ms, 2),
        "utterances": [
            {
                "text": u.text,
                "speaker": u.speaker,
                "start_ms": u.start_ms,
                "end_ms": u.end_ms,
                "is_final": u.is_final,
            }
            for u in utterances
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay a golden call through the pipeline")
    parser.add_argument("--call", required=True, help="Path to call dataset dir")
    parser.add_argument("--output-dir", default="evals/reports", help="Where to write the report")
    args = parser.parse_args()

    call_dir = Path(args.call)
    if not call_dir.exists():
        print(f"ERROR: call dir not found: {call_dir}", file=sys.stderr)
        sys.exit(1)

    result = asyncio.run(run_replay(call_dir))

    output_dir = REPO_ROOT / args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    ts = int(time.time())
    report_path = output_dir / f"replay_{call_dir.name}_{ts}.json"
    report_path.write_text(json.dumps(result, indent=2))

    print(f"Replay complete: {result['utterance_count']} utterances in {result['elapsed_ms']:.1f} ms")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
