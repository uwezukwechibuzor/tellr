"""
Gate M1: JWT auth round-trip — issue a token via the dev endpoint,
verify it carries the correct claims, and test that a tampered token
is rejected.
"""
import time
import uuid

import pytest
import requests

from .conftest import API_URL

TENANT_ID = str(uuid.uuid4())
USER_ID   = str(uuid.uuid4())
ROLE      = "admin"

TIMEOUT = 60
POLL    = 2


def _wait_for_api(timeout: int = TIMEOUT) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = requests.get(f"{API_URL}/health", timeout=3)
            if r.status_code == 200:
                return
        except Exception:
            pass
        time.sleep(POLL)
    raise AssertionError(f"API at {API_URL} did not become ready within {timeout}s")


def test_api_health() -> None:
    _wait_for_api()
    r = requests.get(f"{API_URL}/health", timeout=5)
    assert r.status_code == 200, f"Expected 200, got {r.status_code}"
    body = r.json()
    assert body.get("status") == "ok", f"Unexpected health body: {body}"


def test_token_issue_and_verify() -> None:
    _wait_for_api()

    # Issue token
    r = requests.post(
        f"{API_URL}/auth/token",
        json={"tenant_id": TENANT_ID, "user_id": USER_ID, "role": ROLE},
        timeout=5,
    )
    assert r.status_code == 200, f"Token issue failed: {r.status_code} {r.text}"
    token = r.json().get("token", "")
    assert token, "Response contained no token"

    # Verify token via /api/v1/me
    r2 = requests.get(
        f"{API_URL}/api/v1/me",
        headers={"Authorization": f"Bearer {token}"},
        timeout=5,
    )
    assert r2.status_code == 200, f"/me returned {r2.status_code}: {r2.text}"
    claims = r2.json()
    assert claims["tenant_id"] == TENANT_ID
    assert claims["user_id"]   == USER_ID
    assert claims["role"]      == ROLE
    assert claims["scope"]     == "api"


def test_tampered_token_rejected() -> None:
    _wait_for_api()

    r = requests.post(
        f"{API_URL}/auth/token",
        json={"tenant_id": TENANT_ID, "user_id": USER_ID, "role": "rep"},
        timeout=5,
    )
    token = r.json().get("token", "")

    # Flip the last character of the signature to tamper with it
    tampered = token[:-1] + ("X" if token[-1] != "X" else "Y")
    r2 = requests.get(
        f"{API_URL}/api/v1/me",
        headers={"Authorization": f"Bearer {tampered}"},
        timeout=5,
    )
    assert r2.status_code == 401, (
        f"Expected 401 for tampered token, got {r2.status_code}: {r2.text}"
    )


def test_missing_token_rejected() -> None:
    _wait_for_api()
    r = requests.get(f"{API_URL}/api/v1/me", timeout=5)
    assert r.status_code == 401, (
        f"Expected 401 without token, got {r.status_code}"
    )
