"""Load test — N concurrent call replays with per-stage latency reporting.

Usage (via Makefile):
    make load N=20

Runs N concurrent pipeline replays of a randomly-selected golden call,
measures wall-clock time per replay, and reports p50/p95/p99 latency.
Exits non-zero if p95 end-to-end exceeds the threshold in thresholds.yaml.

Note: ScriptedSTT + FakeClock make replays near-instantaneous; the load
test validates concurrency correctness and framework overhead.  Real
latency enforcement uses actual providers in a staging environment.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
import time
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).parent.parent
DATASETS_DIR = REPO_ROOT / "evals" / "datasets" / "calls"
THRESHOLDS_PATH = REPO_ROOT / "evals" / "thresholds.yaml"


def _percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile: rank = ceil(n * pct / 100), 1-indexed."""
    if not values:
        return 0.0
    import math
    sorted_vals = sorted(values)
    rank = math.ceil(len(sorted_vals) * pct / 100)
    idx = min(rank - 1, len(sorted_vals) - 1)
    return sorted_vals[idx]


async def _timed_replay(call_dir: Path, run_id: int) -> dict:  # type: ignore[type-arg]
    from evals.replay import run_replay
    t0 = time.monotonic()
    result = await run_replay(call_dir)
    elapsed_ms = (time.monotonic() - t0) * 1000
    return {"run_id": run_id, "elapsed_ms": elapsed_ms, **result}


async def _run_load(call_dirs: list[Path], n: int) -> list[dict]:  # type: ignore[type-arg]
    tasks = [
        _timed_replay(random.choice(call_dirs), i)
        for i in range(n)
    ]
    return await asyncio.gather(*tasks)


def main() -> None:
    parser = argparse.ArgumentParser(description="Load test — N concurrent call replays")
    parser.add_argument("--concurrency", "-N", type=int, default=20)
    parser.add_argument("--output-dir", default="evals/reports")
    args = parser.parse_args()

    call_dirs = sorted(d for d in DATASETS_DIR.iterdir() if d.is_dir())
    if not call_dirs:
        print("ERROR: no call directories found", file=sys.stderr)
        sys.exit(1)

    thresholds = yaml.safe_load(THRESHOLDS_PATH.read_text())
    budget_ms = thresholds.get("latency_ms", {}).get("end_to_end", 2000)

    print(f"Running {args.concurrency} concurrent replays...")
    results = asyncio.run(_run_load(call_dirs, args.concurrency))

    latencies = [r["elapsed_ms"] for r in results]
    p50 = _percentile(latencies, 50)
    p95 = _percentile(latencies, 95)
    p99 = _percentile(latencies, 99)

    output_dir = REPO_ROOT / args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    ts = int(time.time())
    report = {
        "timestamp": ts,
        "concurrency": args.concurrency,
        "p50_ms": round(p50, 2),
        "p95_ms": round(p95, 2),
        "p99_ms": round(p99, 2),
        "budget_ms": budget_ms,
        "runs": results,
    }
    report_path = output_dir / f"load_{ts}.json"
    report_path.write_text(json.dumps(report, indent=2))

    print(f"p50={p50:.1f}ms  p95={p95:.1f}ms  p99={p99:.1f}ms  (budget={budget_ms}ms)")
    print(f"Report: {report_path}")

    if p95 > budget_ms:
        print(f"\nLOAD FAIL — p95 {p95:.1f}ms exceeds budget {budget_ms}ms", file=sys.stderr)
        sys.exit(1)

    print("\nLOAD PASS ✓")


if __name__ == "__main__":
    main()
