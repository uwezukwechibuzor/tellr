"""
Gate M0: The gate runner returns non-zero when any test is skipped.
This validates the skip-is-failure invariant of the gate system.
"""
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).parents[3]
GATE_RUNNER = REPO_ROOT / "scripts" / "run_gates.py"


def test_gate_runner_fails_on_skip(tmp_path: Path) -> None:
    """Create a test that skips, run the gate runner, assert non-zero exit."""
    skip_test = tmp_path / "test_intentional_skip.py"
    skip_test.write_text(
        "import pytest\n"
        "def test_will_be_skipped():\n"
        "    pytest.skip('intentional skip — gate runner must catch this')\n"
    )

    result = subprocess.run(
        [sys.executable, str(GATE_RUNNER),
         "--milestone", "0",
         "--test-path", str(skip_test)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )

    assert result.returncode != 0, (
        "Gate runner returned 0 when a test was skipped — it should return non-zero.\n"
        f"stdout: {result.stdout}\nstderr: {result.stderr}"
    )
    # The gate runner or the conftest should produce output indicating a skip/failure
    combined = result.stdout + result.stderr
    # Either "SKIP" in junit output causes non-zero, or conftest converts skip to fail
    # We just need returncode != 0, which we checked above.
