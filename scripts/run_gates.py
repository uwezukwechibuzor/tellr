#!/usr/bin/env python3
"""
Gate runner: runs cumulative gate tests for milestones 0..M.
Fails (exits non-zero) on any test failure OR any test skip.

Usage:
  python scripts/run_gates.py --milestone 2
  python scripts/run_gates.py --milestone 0 --test-path /tmp/test_foo.py
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
GATES_DIR = REPO_ROOT / "tests" / "gates"
DOCS_GATES_DIR = REPO_ROOT / "docs" / "gates"


def run_pytest(test_paths: list[Path], junit_xml: Path) -> subprocess.CompletedProcess:
    cmd = [
        sys.executable, "-m", "pytest",
        "--tb=short",
        "-v",
        f"--junit-xml={junit_xml}",
        *[str(p) for p in test_paths],
    ]
    return subprocess.run(cmd, cwd=REPO_ROOT, capture_output=False)


def parse_junit(xml_path: Path) -> dict:
    """Parse JUnit XML and return summary dict."""
    if not xml_path.exists():
        return {"passed": 0, "failed": 0, "skipped": 0, "errors": 0, "tests": []}

    tree = ET.parse(xml_path)
    root = tree.getroot()

    # JUnit XML may have <testsuite> at root or nested
    suites = root.findall(".//testsuite") or [root]
    tests: list[dict] = []
    total_passed = total_failed = total_skipped = total_errors = 0

    for suite in suites:
        for tc in suite.findall("testcase"):
            name = f"{tc.get('classname', '')}.{tc.get('name', '')}"
            duration = float(tc.get("time", "0"))
            failure = tc.find("failure")
            error = tc.find("error")
            skipped = tc.find("skipped")

            if failure is not None:
                status = "FAILED"
                total_failed += 1
            elif error is not None:
                status = "ERROR"
                total_errors += 1
            elif skipped is not None:
                status = "SKIPPED"
                total_skipped += 1
            else:
                status = "PASSED"
                total_passed += 1

            tests.append({"name": name, "status": status, "duration_s": round(duration, 3)})

    return {
        "passed": total_passed,
        "failed": total_failed,
        "skipped": total_skipped,
        "errors": total_errors,
        "tests": tests,
    }


def write_gate_report(milestone: int, summary: dict, commit: str) -> Path:
    DOCS_GATES_DIR.mkdir(parents=True, exist_ok=True)
    report_path = DOCS_GATES_DIR / f"M{milestone}.md"
    now = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    overall = "PASS" if summary["failed"] == 0 and summary["skipped"] == 0 and summary["errors"] == 0 else "FAIL"

    lines = [
        f"# Gate Report — M{milestone}",
        "",
        f"| | |",
        f"|---|---|",
        f"| **Date** | {now} |",
        f"| **Commit** | `{commit}` |",
        f"| **Overall** | **{overall}** |",
        f"| Passed | {summary['passed']} |",
        f"| Failed | {summary['failed']} |",
        f"| Skipped | {summary['skipped']} |",
        f"| Errors | {summary['errors']} |",
        "",
        "## Test Results",
        "",
        "| Test | Status | Duration |",
        "|---|---|---|",
    ]
    for t in summary["tests"]:
        icon = {"PASSED": "✅", "FAILED": "❌", "SKIPPED": "⚠️", "ERROR": "💥"}.get(t["status"], "?")
        lines.append(f"| `{t['name']}` | {icon} {t['status']} | {t['duration_s']}s |")

    lines.append("")
    report_path.write_text("\n".join(lines))
    return report_path


def get_commit() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        capture_output=True, text=True, cwd=REPO_ROOT
    )
    return result.stdout.strip() or "unknown"


def main() -> int:
    parser = argparse.ArgumentParser(description="Tellr gate runner")
    parser.add_argument("--milestone", "-M", type=int, required=True, help="Highest milestone to run (cumulative 0..M)")
    parser.add_argument("--test-path", type=str, default=None, help="Override: run a specific test file instead of gate dirs")
    args = parser.parse_args()

    if args.test_path:
        # Used by test_gate_runner_fails_on_skip
        test_paths = [Path(args.test_path)]
    else:
        # Cumulative: run all gates 0..M
        test_paths = []
        for m in range(args.milestone + 1):
            gate_dir = GATES_DIR / f"m{m}"
            if gate_dir.exists():
                test_paths.append(gate_dir)
            else:
                print(f"WARNING: gate dir {gate_dir} does not exist — skipping milestone {m}", file=sys.stderr)

    if not test_paths:
        print("ERROR: no gate test directories found", file=sys.stderr)
        return 1

    junit_xml = REPO_ROOT / "docs" / "gates" / f"junit_m{args.milestone}.xml"
    junit_xml.parent.mkdir(parents=True, exist_ok=True)

    print(f"\n{'='*60}")
    print(f"  Running gate tests  M={args.milestone}")
    print(f"  Paths: {[str(p) for p in test_paths]}")
    print(f"{'='*60}\n")

    proc = run_pytest(test_paths, junit_xml)
    summary = parse_junit(junit_xml)

    commit = get_commit()
    # Skip writing the gate report when --test-path is used; that mode is only for
    # internal test-infrastructure checks (e.g. test_gate_runner_fails_on_skip) and
    # must not overwrite the real milestone report.
    if args.test_path:
        report_path = Path("<skipped — test-path mode>")
    else:
        report_path = write_gate_report(args.milestone, summary, commit)

    print(f"\n{'='*60}")
    print(f"  Gate M{args.milestone} summary")
    print(f"  Passed:  {summary['passed']}")
    print(f"  Failed:  {summary['failed']}")
    print(f"  Skipped: {summary['skipped']}")
    print(f"  Errors:  {summary['errors']}")
    print(f"  Report:  {report_path}")
    print(f"{'='*60}\n")

    # Fail on any skip — gate tests must never be skipped
    if summary["skipped"] > 0:
        print(f"GATE FAIL: {summary['skipped']} test(s) were skipped. Gate tests must not be skipped.", file=sys.stderr)
        return 2

    if summary["failed"] > 0 or summary["errors"] > 0:
        print(f"GATE FAIL: {summary['failed']} failure(s), {summary['errors']} error(s).", file=sys.stderr)
        return 1

    print("GATE PASS ✓")
    return 0


if __name__ == "__main__":
    sys.exit(main())
