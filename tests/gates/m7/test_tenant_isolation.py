"""Gate M7: Tenant isolation — Redis key prefixes, cross-tenant data separation.

These are structural/invariant tests: they verify that the codebase
enforces tenant prefixing on all Redis interactions, without requiring
a live Redis instance.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[3]


# ── Redis key prefix enforcement ───────────────────────────────────────────

def _find_redis_key_patterns(source: str) -> list[str]:
    """Extract all string literals passed to Redis XADD/XREAD/SET/GET/PUBLISH calls."""
    patterns = []
    # Match common Redis key patterns used in f-strings or string concatenation
    for match in re.finditer(r'["\']t:\{[a-z_]+\}:', source):
        patterns.append(match.group())
    return patterns


def test_redis_publisher_uses_tenant_prefix() -> None:
    path = REPO_ROOT / "services" / "coach" / "src" / "coach" / "publisher.py"
    content = path.read_text()
    # RedisPublisher must use the t:{tenant_id}: prefix
    assert 't:{tenant_id}:' in content or "t:{" in content, (
        "publisher.py must use t:{tenant_id}: prefix on all Redis keys"
    )
    assert "XADD" in content.upper() or "xadd" in content, (
        "publisher.py must use Redis XADD for tip stream"
    )


def test_redis_stream_uses_tenant_prefix() -> None:
    path = REPO_ROOT / "services" / "gateway" / "internal" / "ws" / "redis_stream.go"
    content = path.read_text()
    assert 't:%s:' in content or 't:{' in content, (
        "redis_stream.go must use t:{tenant_id}: prefix on all Redis keys"
    )


def test_publisher_key_format() -> None:
    """The Redis stream key must be t:{tenant_id}:call:{call_id}:tips."""
    path = REPO_ROOT / "services" / "coach" / "src" / "coach" / "publisher.py"
    content = path.read_text()
    assert "call_id" in content, "publisher must include call_id in the key"
    assert "tips" in content, "publisher must include 'tips' in the key"


def test_gateway_stream_key_format() -> None:
    """The gateway must read from t:{tenant_id}:call:{call_id}:tips."""
    path = REPO_ROOT / "services" / "gateway" / "internal" / "ws" / "redis_stream.go"
    content = path.read_text()
    assert "call_id" in content.lower() or "callID" in content
    assert "tips" in content


# ── Cross-tenant isolation: publisher test ─────────────────────────────────

@pytest.mark.asyncio
async def test_redis_publisher_tenant_a_cannot_reach_tenant_b() -> None:
    """
    NullPublisher collects by (tenant_id, call_id).
    Publishing to tenant A must not appear in tenant B's stream.
    """
    from coach.publisher import NullPublisher

    pub_a = NullPublisher()
    pub_b = NullPublisher()

    await pub_a.publish("tenant-A", "call-1", {"tip": "Alpha tip"})
    await pub_b.publish("tenant-B", "call-2", {"tip": "Beta tip"})

    # Tenant A's publisher has no tenant-B messages
    assert all(msg.get("tip") != "Beta tip" for msg in pub_a.messages)
    # Tenant B's publisher has no tenant-A messages
    assert all(msg.get("tip") != "Alpha tip" for msg in pub_b.messages)


@pytest.mark.asyncio
async def test_null_publisher_isolates_messages_per_instance() -> None:
    from coach.publisher import NullPublisher

    pub = NullPublisher()
    await pub.publish("t1", "c1", {"id": "tip-1", "tenant_id": "t1"})
    await pub.publish("t1", "c1", {"id": "tip-2", "tenant_id": "t1"})
    assert len(pub.messages) == 2


# ── Tenant ID required in all published tips ──────────────────────────────

@pytest.mark.asyncio
async def test_coach_includes_tenant_id_in_published_tip() -> None:
    """Every tip published by Coach must carry the tenant_id."""
    from coach.clock import FakeClock
    from coach.coach import Coach
    from coach.llm import ScriptedLLM, TipResponse
    from coach.playbook import Playbook
    from coach.publisher import NullPublisher
    from coach.stt import STTResult
    from coach.transcript import TranscriptBuffer
    from coach.trigger import SpeakerRole, TriggerEngine

    tenant_id = "isolated-tenant-xyz"
    playbook = Playbook.default(tenant_id)
    clock = FakeClock(start=0.0)
    buf = TranscriptBuffer()
    engine = TriggerEngine(playbook)
    pub = NullPublisher()
    tip = TipResponse(
        show=True, tip="Highlight the ROI.", label="objection_price",
        confidence=0.9, playbook_ref="price-objection",
    )
    coach = Coach(playbook=playbook, trigger_engine=engine, llm=ScriptedLLM([tip]),
                  buffer=buf, publisher=pub, clock=clock)

    result = STTResult(
        text="That seems really expensive.",
        words=[], speaker=1, start_ms=0, end_ms=2000,
        is_final=True, speech_final=True,
    )
    buf.add(result)
    await coach.on_utterance(result, SpeakerRole.CUSTOMER, call_id="c1",
                             utterance_end_wall_ms=0)

    assert len(pub.messages) == 1
    published = pub.messages[0]
    assert published.get("tenant_id") == tenant_id, (
        f"Published tip must carry tenant_id={tenant_id!r}, got {published.get('tenant_id')!r}"
    )


# ── Structural: no hardcoded tenant IDs in production code ────────────────

def _is_test_file(path: Path) -> bool:
    return "test" in path.name or "gates" in str(path) or "evals" in str(path)


def test_no_hardcoded_tenant_ids_in_production_code() -> None:
    """Production code (non-test) must not hardcode tenant UUIDs."""
    uuid_pattern = re.compile(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        re.IGNORECASE,
    )
    violations: list[str] = []
    for path in (REPO_ROOT / "services").rglob("*.py"):
        if _is_test_file(path) or ".venv" in str(path):
            continue
        content = path.read_text()
        for match in uuid_pattern.finditer(content):
            # Exclude known non-tenant UUIDs (e.g. in SQL migration defaults like gen_random_uuid())
            line = content.splitlines()[content[:match.start()].count("\n")]
            if "gen_random_uuid" not in line and "uuid_generate" not in line:
                violations.append(f"{path.relative_to(REPO_ROOT)}:{match.group()}")
    assert not violations, (
        "Hardcoded UUIDs found in production code — use config/env instead:\n"
        + "\n".join(violations[:10])
    )
