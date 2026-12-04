"""Gate M5: Gateway Go unit tests pass with zero failures."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[3]
GATEWAY_DIR = REPO_ROOT / "services" / "gateway"


def test_gateway_go_mod_exists() -> None:
    assert (GATEWAY_DIR / "go.mod").is_file(), "services/gateway/go.mod missing"


def test_gateway_internal_packages_exist() -> None:
    for pkg in ("auth", "config", "ws"):
        assert (GATEWAY_DIR / "internal" / pkg).is_dir(), f"services/gateway/internal/{pkg}/ missing"


def test_gateway_auth_source_exists() -> None:
    assert (GATEWAY_DIR / "internal" / "auth" / "jwt.go").is_file()
    assert (GATEWAY_DIR / "internal" / "auth" / "jwt_test.go").is_file()


def test_gateway_ws_handler_exists() -> None:
    assert (GATEWAY_DIR / "internal" / "ws" / "handler.go").is_file()
    assert (GATEWAY_DIR / "internal" / "ws" / "handler_test.go").is_file()
    assert (GATEWAY_DIR / "internal" / "ws" / "stream.go").is_file()
    assert (GATEWAY_DIR / "internal" / "ws" / "redis_stream.go").is_file()


def test_gateway_unit_tests_pass() -> None:
    """Run `go test ./...` in services/gateway — all tests must pass."""
    result = subprocess.run(
        ["go", "test", "./...", "-count=1", "-timeout=30s"],
        cwd=GATEWAY_DIR,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.fail(
            f"gateway unit tests failed (exit {result.returncode}):\n"
            f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )


def test_gateway_ws_handler_no_service_required() -> None:
    """The handler_test.go is hermetic (uses fakeTipStream, no Redis/Docker)."""
    result = subprocess.run(
        ["go", "test", "./internal/ws/...", "-count=1", "-timeout=30s", "-v", "-run", "TestHandler"],
        cwd=GATEWAY_DIR,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.fail(
            f"ws handler tests failed (exit {result.returncode}):\n"
            f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )
    # Verify all TestHandler_ tests ran
    for test_name in [
        "TestHandler_ValidTokenConnects",
        "TestHandler_InvalidTokenRejects",
        "TestHandler_WrongScopeRejects",
        "TestHandler_ApiScopeAllowsAnyCall",
        "TestHandler_TipDeliveredToClient",
        "TestHandler_MissingCallIDRejects",
    ]:
        assert test_name in result.stdout, f"Expected test {test_name!r} in output"


def test_gateway_auth_scope_allows_call() -> None:
    """The auth.ScopeAllowsCall unit tests cover all scope combinations."""
    result = subprocess.run(
        ["go", "test", "./internal/auth/...", "-count=1", "-timeout=30s", "-v", "-run", "TestScopeAllowsCall"],
        cwd=GATEWAY_DIR,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.fail(f"auth scope test failed:\n{result.stdout}\n{result.stderr}")
    assert "TestScopeAllowsCall" in result.stdout


def test_gateway_auth_rejects_expired_token() -> None:
    result = subprocess.run(
        ["go", "test", "./internal/auth/...", "-count=1", "-timeout=30s", "-v", "-run", "TestVerify_ExpiredToken"],
        cwd=GATEWAY_DIR,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.fail(f"expired token test failed:\n{result.stdout}\n{result.stderr}")


def test_gateway_auth_rejects_tampered_token() -> None:
    result = subprocess.run(
        ["go", "test", "./internal/auth/...", "-count=1", "-timeout=30s", "-v", "-run", "TestVerify_TamperedSignature"],
        cwd=GATEWAY_DIR,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.fail(f"tamper test failed:\n{result.stdout}\n{result.stderr}")
