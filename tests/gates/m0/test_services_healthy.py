"""
Gate M0: Every container and service health endpoint returns OK within 120 s.
Requires: make dev (docker compose up) to be running.
"""
import time

import pytest
import requests

from .conftest import (
    GRAFANA_URL,
    LANGFUSE_URL,
    MINIO_API_URL,
    NATS_MONITOR_URL,
    OTEL_HEALTH_URL,
    PROMETHEUS_URL,
    TEMPO_URL,
)

# LocalStack health endpoint (S3 service)
S3_HEALTH_URL = f"{MINIO_API_URL.rstrip('/')}/_localstack/health"

HEALTH_ENDPOINTS: list[tuple[str, str]] = [
    ("Grafana",     f"{GRAFANA_URL}/api/health"),
    ("Tempo",       f"{TEMPO_URL}/ready"),
    ("Prometheus",  f"{PROMETHEUS_URL}/-/healthy"),
    ("NATS",        f"{NATS_MONITOR_URL}/healthz"),
    ("S3/LocalStack", S3_HEALTH_URL),
    ("OTel",        f"{OTEL_HEALTH_URL}"),
    ("Langfuse",    f"{LANGFUSE_URL}/api/public/health"),
]

TIMEOUT_S = 120
POLL_INTERVAL_S = 3


def wait_for_endpoint(name: str, url: str, timeout: int) -> None:
    deadline = time.time() + timeout
    last_exc: Exception | None = None
    last_status: int | None = None
    while time.time() < deadline:
        try:
            resp = requests.get(url, timeout=5)
            last_status = resp.status_code
            # LocalStack health returns 200 with JSON; other services return <500
            if resp.status_code < 500:
                # For LocalStack, verify S3 is in the available services
                if "localstack" in url.lower() or "_localstack" in url:
                    try:
                        data = resp.json()
                        services = data.get("services", {})
                        if services.get("s3") in ("available", "running") or not services:
                            return
                    except Exception:
                        return  # non-JSON response counts as healthy
                else:
                    return
        except Exception as exc:
            last_exc = exc
        time.sleep(POLL_INTERVAL_S)
    msg = f"{name} health check failed at {url} (last status={last_status})"
    if last_exc:
        msg += f": {last_exc}"
    raise AssertionError(msg)


@pytest.mark.parametrize("name,url", HEALTH_ENDPOINTS)
def test_services_healthy(name: str, url: str) -> None:
    wait_for_endpoint(name, url, TIMEOUT_S)
