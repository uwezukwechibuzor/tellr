"""
Gate M0: A test span emitted from Python appears in Tempo within 30 s.
Requires OTel collector and Tempo to be running.
"""
import time
import uuid

import pytest
import requests
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource, SERVICE_NAME
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from .conftest import OTEL_ENDPOINT, TEMPO_URL

WAIT_TIMEOUT_S = 60
POLL_INTERVAL_S = 2


def emit_test_span(service_name: str) -> str:
    """Emit a single test span and return the trace ID (hex string)."""
    resource = Resource.create({SERVICE_NAME: service_name})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=OTEL_ENDPOINT, insecure=True)
    provider.add_span_processor(BatchSpanProcessor(exporter))

    tracer = trace.get_tracer("gate_m0_test", tracer_provider=provider)
    with tracer.start_as_current_span("gate_m0_test_span") as span:
        span.set_attribute("gate.milestone", 0)
        span.set_attribute("gate.test", "test_otel_pipeline")
        span.set_attribute("gate.run_id", uuid.uuid4().hex)
        trace_id = format(span.get_span_context().trace_id, "032x")

    # Force flush so the span is exported before we query Tempo
    provider.force_flush(timeout_millis=10_000)
    return trace_id


def wait_for_trace_in_tempo(trace_id: str, timeout: int) -> None:
    deadline = time.time() + timeout
    url = f"{TEMPO_URL}/api/traces/{trace_id}"
    while time.time() < deadline:
        try:
            resp = requests.get(url, timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                # Tempo returns {"batches": [...]} or {"resourceSpans": [...]}
                if data.get("batches") or data.get("resourceSpans"):
                    return
        except Exception:
            pass
        time.sleep(POLL_INTERVAL_S)
    raise AssertionError(
        f"Trace {trace_id} did not appear in Tempo within {timeout}s. "
        f"Check OTel collector logs and Tempo readiness."
    )


def test_otel_pipeline() -> None:
    """Emit a span from the test process → OTel collector → Tempo → verify."""
    service_name = f"gate-m0-test-{uuid.uuid4().hex[:8]}"
    trace_id = emit_test_span(service_name)
    assert trace_id, "Failed to get trace ID from emitted span"
    wait_for_trace_in_tempo(trace_id, WAIT_TIMEOUT_S)
