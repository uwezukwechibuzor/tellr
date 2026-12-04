"""
Gate M0: Regenerating contracts produces no git diff — codegen is deterministic
and all generated files are checked in.
"""
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).parents[3]


def test_contracts_codegen_fresh() -> None:
    # Regenerate
    result = subprocess.run(
        [sys.executable, "packages/contracts/codegen/generate.py"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, (
        f"Codegen script failed:\nstdout: {result.stdout}\nstderr: {result.stderr}"
    )

    # Check for git diff in the generated directories
    diff_result = subprocess.run(
        ["git", "diff", "--name-only",
         "packages/contracts/gen/"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    changed = diff_result.stdout.strip()
    assert not changed, (
        "Codegen produced a diff — generated files are out of date. "
        "Run `make contracts` and commit the changes.\n"
        f"Changed files:\n{changed}"
    )

    # Also check for untracked files
    untracked_result = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard",
         "packages/contracts/gen/"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    untracked = untracked_result.stdout.strip()
    assert not untracked, (
        "Codegen produced new untracked files. "
        "Run `make contracts` and `git add` them.\n"
        f"Untracked:\n{untracked}"
    )
