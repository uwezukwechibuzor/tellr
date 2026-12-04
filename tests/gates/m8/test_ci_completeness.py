"""Gate M8: CI completeness — workflow runs the latest completed milestone gate."""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).parents[3]
CI_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "ci.yml"


def test_ci_workflow_exists() -> None:
    assert CI_WORKFLOW.is_file(), ".github/workflows/ci.yml must exist"


def test_ci_runs_gate_milestone_7_or_higher() -> None:
    """CI must run cumulative gate at milestone 7 (the latest complete milestone)."""
    content = CI_WORKFLOW.read_text()
    # Accept --milestone 7 or --milestone 8 (if M8 gate is added to CI later)
    assert "--milestone 7" in content or "--milestone 8" in content, (
        "CI must run 'scripts/run_gates.py --milestone 7' (or higher). "
        "Currently only running --milestone 0 means regressions in M1–M7 aren't caught."
    )


def test_ci_does_not_only_run_milestone_0() -> None:
    """CI must not still be running only --milestone 0."""
    content = CI_WORKFLOW.read_text()
    # If the ONLY milestone reference is 0, that's a failure
    has_milestone_0_only = "--milestone 0" in content and "--milestone 7" not in content
    assert not has_milestone_0_only, (
        "CI still runs --milestone 0 only. Update to --milestone 7."
    )


def test_ci_has_gate_report_upload() -> None:
    """CI must upload the gate report as an artifact."""
    content = CI_WORKFLOW.read_text()
    assert "gate" in content and "upload-artifact" in content, (
        "CI must upload the gate report artifact"
    )


def test_ci_references_run_gates_script() -> None:
    """CI must call scripts/run_gates.py."""
    content = CI_WORKFLOW.read_text()
    assert "run_gates.py" in content, "CI must call scripts/run_gates.py"


def test_run_gates_script_exists() -> None:
    assert (REPO_ROOT / "scripts" / "run_gates.py").is_file()


def test_run_gates_accepts_milestone_flag() -> None:
    content = (REPO_ROOT / "scripts" / "run_gates.py").read_text()
    assert "--milestone" in content, "run_gates.py must accept --milestone flag"


def test_gate_dirs_exist_for_all_milestones() -> None:
    """Gate test directories must exist for M0 through M8."""
    gates_dir = REPO_ROOT / "tests" / "gates"
    for n in range(9):  # M0..M8
        gate_path = gates_dir / f"m{n}"
        assert gate_path.is_dir(), f"Missing gate test directory: tests/gates/m{n}/"
