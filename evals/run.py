"""Full eval suite — runs all golden calls and checks aggregate metrics.

Usage (via Makefile):
    make eval

Discovers all call dirs under evals/datasets/calls/, replays each,
loads expected_tips.json if present, computes aggregate metrics,
compares against evals/thresholds.yaml, and exits non-zero on regression.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

import yaml

from evals.replay import run_replay
from evals.scorers import CallMetrics, Moment, aggregate

REPO_ROOT = Path(__file__).parent.parent
DATASETS_DIR = REPO_ROOT / "evals" / "datasets" / "calls"
THRESHOLDS_PATH = REPO_ROOT / "evals" / "thresholds.yaml"


def _load_thresholds() -> dict:  # type: ignore[type-arg]
    return yaml.safe_load(THRESHOLDS_PATH.read_text())


def _load_moments(call_dir: Path) -> list[Moment]:
    tips_path = call_dir / "expected_tips.json"
    if not tips_path.exists():
        return []
    data = json.loads(tips_path.read_text())
    return [
        Moment(
            utterance_index=m["utterance_index"],
            label=m["label"],
            speaker_role=m["speaker_role"],
        )
        for m in data.get("moments", [])
    ]


async def _run_all() -> list[dict]:  # type: ignore[type-arg]
    call_dirs = sorted(d for d in DATASETS_DIR.iterdir() if d.is_dir())
    if not call_dirs:
        print("WARNING: no call directories found under evals/datasets/calls/", file=sys.stderr)
        return []
    tasks = [run_replay(d) for d in call_dirs]
    return await asyncio.gather(*tasks)


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description="Run full eval suite")
    parser.add_argument("--output-dir", default="evals/reports")
    args = parser.parse_args()

    thresholds = _load_thresholds()
    results = asyncio.run(_run_all())

    all_metrics: list[CallMetrics] = []
    for r in results:
        call_dir = Path(r["call_dir"])
        moments = _load_moments(call_dir)
        cm = CallMetrics(
            tips=[],       # M4+ will populate tips from coach LLM output
            moments=moments,
            call_duration_ms=r["utterances"][-1]["end_ms"] if r["utterances"] else 0,
        )
        all_metrics.append(cm)

    agg = aggregate(all_metrics)

    output_dir = REPO_ROOT / args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    ts = int(time.time())
    report = {
        "timestamp": ts,
        "calls": len(results),
        "metrics": agg,
        "thresholds": thresholds,
        "results": results,
    }
    report_path = output_dir / f"{ts}.json"
    report_path.write_text(json.dumps(report, indent=2))

    # Write markdown summary
    md_path = output_dir / f"{ts}.md"
    lines = [
        "# Eval Report",
        "",
        f"Calls: {len(results)}",
        "",
        "## Metrics",
        "",
        "| Metric | Value | Threshold | Status |",
        "|---|---|---|---|",
    ]
    checks = [
        ("precision", agg["precision"], thresholds["tip_precision"], "≥"),
        ("recall", agg["recall"], thresholds["moment_recall"], "≥"),
        ("false_tip_rate_per_10min", agg["false_tip_rate_per_10min"], thresholds["false_tip_rate_per_10min"], "≤"),
        ("stale_tip_rate_pct", agg["stale_tip_rate_pct"], thresholds["stale_tip_rate_pct"], "≤"),
    ]
    failures = []
    for name, value, threshold, op in checks:
        if op == "≥":
            ok = value >= threshold
        else:
            ok = value <= threshold
        status = "✅" if ok else "❌"
        lines.append(f"| {name} | {value:.3f} | {op}{threshold} | {status} |")
        if not ok:
            failures.append(f"{name}: {value:.3f} (threshold {op}{threshold})")
    md_path.write_text("\n".join(lines) + "\n")

    print(f"Eval complete: {len(results)} calls")
    print(f"Report: {report_path}")
    print(f"Summary: {md_path}")
    for name, value, _, _ in checks:
        print(f"  {name}: {value:.3f}")

    if failures:
        print("\nEVAL FAIL — metric(s) below threshold:", file=sys.stderr)
        for f in failures:
            print(f"  {f}", file=sys.stderr)
        sys.exit(1)

    print("\nEVAL PASS ✓")


if __name__ == "__main__":
    main()
