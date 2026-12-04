"""Gate M7: Security hardening — webhook signature verification, payload limits."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[3]
API_DIR = REPO_ROOT / "services" / "api"
GATEWAY_DIR = REPO_ROOT / "services" / "gateway"


# ── Webhook signature verification (Go) ───────────────────────────────────

def test_webhook_verify_go_source_exists() -> None:
    assert (API_DIR / "internal" / "webhook" / "verify.go").is_file()
    assert (API_DIR / "internal" / "webhook" / "verify_test.go").is_file()


def test_webhook_verify_go_tests_pass() -> None:
    result = subprocess.run(
        ["go", "test", "./internal/webhook/...", "-count=1", "-timeout=20s", "-v"],
        cwd=API_DIR,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.fail(
            f"webhook Go tests failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )


def test_webhook_verify_covers_all_cases() -> None:
    """The Go tests must cover valid signature, wrong secret, tampered body, and empty header."""
    path = API_DIR / "internal" / "webhook" / "verify_test.go"
    content = path.read_text()
    for func in ("ValidBase64Sig", "WrongSecret", "TamperedBody", "EmptyHeader"):
        assert func in content, f"webhook test must cover {func}"


# ── Payload size limit middleware (Go) ────────────────────────────────────

def test_limit_body_middleware_exists() -> None:
    path = API_DIR / "internal" / "middleware" / "middleware.go"
    content = path.read_text()
    assert "LimitBody" in content, "LimitBody middleware must exist in middleware.go"
    assert "MaxBytesReader" in content, "LimitBody must use http.MaxBytesReader"
    assert "StatusRequestEntityTooLarge" in content, "LimitBody must return 413"


def test_limit_body_middleware_go_tests_pass() -> None:
    result = subprocess.run(
        ["go", "test", "./internal/middleware/...", "-count=1", "-timeout=20s", "-v"],
        cwd=API_DIR,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.fail(
            f"middleware Go tests failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )


def test_limit_body_tests_cover_over_limit() -> None:
    path = API_DIR / "internal" / "middleware" / "middleware_test.go"
    content = path.read_text()
    assert "OverLimit" in content or "413" in content, (
        "middleware tests must verify 413 is returned for oversized bodies"
    )


# ── Circuit breaker source file ────────────────────────────────────────────

def test_circuit_breaker_source_exists() -> None:
    path = REPO_ROOT / "services" / "coach" / "src" / "coach" / "circuit_breaker.py"
    assert path.is_file()
    content = path.read_text()
    assert "CircuitBreaker" in content
    assert "CircuitState" in content
    assert "CircuitOpenError" in content


def test_circuit_breaker_has_all_states() -> None:
    path = REPO_ROOT / "services" / "coach" / "src" / "coach" / "circuit_breaker.py"
    content = path.read_text()
    for state in ("CLOSED", "OPEN", "HALF_OPEN"):
        assert state in content, f"CircuitState.{state} must be defined"


# ── API and gateway run Go tests cleanly ──────────────────────────────────

def test_api_all_go_tests_pass() -> None:
    result = subprocess.run(
        ["go", "test", "./...", "-count=1", "-timeout=30s"],
        cwd=API_DIR,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.fail(
            f"services/api Go tests failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )


def test_gateway_all_go_tests_pass() -> None:
    result = subprocess.run(
        ["go", "test", "./...", "-count=1", "-timeout=30s"],
        cwd=GATEWAY_DIR,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.fail(
            f"services/gateway Go tests failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )
