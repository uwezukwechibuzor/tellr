"""Gate M7: Circuit breaker — state machine, async calls, failure isolation."""
from __future__ import annotations

import asyncio

import pytest

from coach.circuit_breaker import (
    CircuitBreaker,
    CircuitOpenError,
    CircuitState,
)


async def _success() -> str:
    return "ok"


async def _fail() -> str:
    raise RuntimeError("service down")


# ── Initial state ──────────────────────────────────────────────────────────

def test_circuit_breaker_starts_closed() -> None:
    cb = CircuitBreaker("test", failure_threshold=3)
    assert cb.state == CircuitState.CLOSED
    assert not cb.is_open


# ── CLOSED → OPEN transition ───────────────────────────────────────────────

@pytest.mark.asyncio
async def test_circuit_opens_after_threshold() -> None:
    cb = CircuitBreaker("test", failure_threshold=3, reset_timeout_s=999)
    for _ in range(3):
        with pytest.raises(RuntimeError):
            await cb.call(_fail)
    assert cb.state == CircuitState.OPEN


@pytest.mark.asyncio
async def test_circuit_does_not_open_before_threshold() -> None:
    cb = CircuitBreaker("test", failure_threshold=3, reset_timeout_s=999)
    for _ in range(2):
        with pytest.raises(RuntimeError):
            await cb.call(_fail)
    assert cb.state == CircuitState.CLOSED


# ── OPEN behaviour ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_open_circuit_rejects_immediately() -> None:
    cb = CircuitBreaker("test", failure_threshold=1, reset_timeout_s=999)
    with pytest.raises(RuntimeError):
        await cb.call(_fail)
    assert cb.is_open
    with pytest.raises(CircuitOpenError) as exc_info:
        await cb.call(_success)
    assert "OPEN" in str(exc_info.value)


@pytest.mark.asyncio
async def test_open_circuit_error_includes_name() -> None:
    cb = CircuitBreaker("my-stt", failure_threshold=1, reset_timeout_s=999)
    with pytest.raises(RuntimeError):
        await cb.call(_fail)
    with pytest.raises(CircuitOpenError) as exc_info:
        await cb.call(_success)
    assert "my-stt" in str(exc_info.value)


# ── OPEN → HALF_OPEN → CLOSED ─────────────────────────────────────────────

@pytest.mark.asyncio
async def test_circuit_transitions_to_half_open_after_timeout() -> None:
    cb = CircuitBreaker("test", failure_threshold=1, reset_timeout_s=0.0)
    with pytest.raises(RuntimeError):
        await cb.call(_fail)
    assert cb.is_open
    # After 0s timeout, next call should probe (not raise CircuitOpenError)
    result = await cb.call(_success)
    assert result == "ok"
    # With success_threshold=2 (default), still need one more success
    assert cb.state == CircuitState.HALF_OPEN


@pytest.mark.asyncio
async def test_circuit_closes_after_success_threshold() -> None:
    cb = CircuitBreaker("test", failure_threshold=1, reset_timeout_s=0.0, success_threshold=2)
    with pytest.raises(RuntimeError):
        await cb.call(_fail)
    # Two consecutive successes in half-open → CLOSED
    await cb.call(_success)
    await cb.call(_success)
    assert cb.state == CircuitState.CLOSED


@pytest.mark.asyncio
async def test_half_open_failure_reopens_circuit() -> None:
    cb = CircuitBreaker("test", failure_threshold=1, reset_timeout_s=0.0)
    with pytest.raises(RuntimeError):
        await cb.call(_fail)
    # Probe fails → back to OPEN
    with pytest.raises(RuntimeError):
        await cb.call(_fail)
    assert cb.state == CircuitState.OPEN


# ── Success resets failure counter ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_success_resets_failure_count() -> None:
    cb = CircuitBreaker("test", failure_threshold=3, reset_timeout_s=999)
    for _ in range(2):
        with pytest.raises(RuntimeError):
            await cb.call(_fail)
    await cb.call(_success)  # resets failures
    # Need 3 more failures to open
    for _ in range(2):
        with pytest.raises(RuntimeError):
            await cb.call(_fail)
    assert cb.state == CircuitState.CLOSED  # only 2 more failures, still < 3


# ── reset() ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_reset_forces_closed() -> None:
    cb = CircuitBreaker("test", failure_threshold=1, reset_timeout_s=999)
    with pytest.raises(RuntimeError):
        await cb.call(_fail)
    assert cb.is_open
    cb.reset()
    assert cb.state == CircuitState.CLOSED
    result = await cb.call(_success)
    assert result == "ok"


# ── Concurrent calls ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_concurrent_calls_state_consistent() -> None:
    cb = CircuitBreaker("test", failure_threshold=10, reset_timeout_s=999)

    async def mixed_call(should_fail: bool) -> None:
        if should_fail:
            with pytest.raises(RuntimeError):
                await cb.call(_fail)
        else:
            await cb.call(_success)

    # 5 successes + 5 failures concurrently — should not panic or corrupt state
    tasks = [mixed_call(i % 2 == 0) for i in range(10)]
    await asyncio.gather(*tasks)
    # State may vary, but it should be a valid state
    assert cb.state in (CircuitState.CLOSED, CircuitState.OPEN, CircuitState.HALF_OPEN)
