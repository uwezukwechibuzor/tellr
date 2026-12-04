"""Gate M5: Extension TypeScript unit tests pass with zero failures."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[3]
EXTENSION_DIR = REPO_ROOT / "apps" / "extension"


def test_extension_node_modules_installed() -> None:
    nm = EXTENSION_DIR / "node_modules"
    assert nm.is_dir(), (
        "apps/extension/node_modules not found — run `pnpm install` from the repo root"
    )
    # Check vitest binary exists
    vitest_bin = nm / ".bin" / "vitest"
    assert vitest_bin.is_file() or vitest_bin.is_symlink(), "vitest binary not found in node_modules/.bin"


def test_extension_vitest_passes() -> None:
    """Run vitest in apps/extension — all tests must pass."""
    result = subprocess.run(
        ["npx", "vitest", "run", "--reporter=verbose"],
        cwd=EXTENSION_DIR,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        pytest.fail(
            f"extension vitest failed (exit {result.returncode}):\n"
            f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )


def test_extension_all_type_tests_ran() -> None:
    """makeWsUrl, parseTipMessage, tipWordCount tests must all pass."""
    result = subprocess.run(
        ["npx", "vitest", "run", "--reporter=verbose"],
        cwd=EXTENSION_DIR,
        capture_output=True,
        text=True,
        timeout=60,
    )
    output = result.stdout + result.stderr
    required_tests = [
        "makeWsUrl",
        "parseTipMessage",
        "tipWordCount",
        "createTipElement",
    ]
    for test in required_tests:
        assert test in output, f"Expected test suite {test!r} to appear in vitest output"


def test_extension_no_failing_tests() -> None:
    """Zero failures reported by vitest."""
    result = subprocess.run(
        ["npx", "vitest", "run", "--reporter=json"],
        cwd=EXTENSION_DIR,
        capture_output=True,
        text=True,
        timeout=60,
    )
    # Even if exit code is non-zero, check the JSON output
    output = result.stdout
    try:
        import json
        # Find the JSON object in output (vitest prints JSON to stdout)
        idx = output.find("{")
        if idx >= 0:
            data = json.loads(output[idx:])
            num_failed = data.get("numFailedTests", 0)
            assert num_failed == 0, f"vitest reported {num_failed} failed test(s)"
        else:
            # Fallback: check exit code
            if result.returncode != 0:
                pytest.fail(f"vitest exited {result.returncode}:\n{result.stdout}\n{result.stderr}")
    except (json.JSONDecodeError, ValueError):
        if result.returncode != 0:
            pytest.fail(f"vitest exited {result.returncode}:\n{result.stdout}\n{result.stderr}")


def test_types_ts_exports_make_ws_url() -> None:
    """src/types.ts must export makeWsUrl (used by background.ts)."""
    types_path = EXTENSION_DIR / "src" / "types.ts"
    content = types_path.read_text()
    assert "export function makeWsUrl" in content, "makeWsUrl not exported from src/types.ts"


def test_types_ts_exports_parse_tip_message() -> None:
    types_path = EXTENSION_DIR / "src" / "types.ts"
    content = types_path.read_text()
    assert "export function parseTipMessage" in content


def test_background_imports_make_ws_url() -> None:
    """background.ts must use makeWsUrl from types.ts."""
    bg_path = EXTENSION_DIR / "src" / "background.ts"
    content = bg_path.read_text()
    assert "makeWsUrl" in content, "background.ts does not use makeWsUrl"


def test_background_has_reconnect_logic() -> None:
    """background.ts must implement reconnect with exponential backoff."""
    bg_path = EXTENSION_DIR / "src" / "background.ts"
    content = bg_path.read_text()
    assert "reconnect" in content.lower(), "background.ts missing reconnect logic"
    assert "RECONNECT" in content, "background.ts missing RECONNECT constants"


def test_sidepanel_has_tip_lifetime_constant() -> None:
    sp_path = EXTENSION_DIR / "src" / "sidepanel.ts"
    content = sp_path.read_text()
    assert "TIP_LIFETIME_MS" in content, "sidepanel.ts missing TIP_LIFETIME_MS"


def test_sidepanel_listens_for_messages() -> None:
    sp_path = EXTENSION_DIR / "src" / "sidepanel.ts"
    content = sp_path.read_text()
    assert "onMessage" in content, "sidepanel.ts must listen for chrome.runtime.onMessage"


def test_sidepanel_handles_all_message_types() -> None:
    sp_path = EXTENSION_DIR / "src" / "sidepanel.ts"
    content = sp_path.read_text()
    for msg_type in ("connected", "disconnected", "error", "tip"):
        assert f'"{msg_type}"' in content or f"'{msg_type}'" in content, (
            f"sidepanel.ts must handle message type {msg_type!r}"
        )
