"""Circuit breaker for external service calls (STT, LLM, etc.).

State machine:
  CLOSED    → normal operation; failures increment counter
  OPEN      → all calls rejected immediately with CircuitOpenError
  HALF_OPEN → probe mode; one test call allowed every reset_timeout_s

Transitions:
  CLOSED  → OPEN      when failure_threshold consecutive failures
  OPEN    → HALF_OPEN after reset_timeout_s seconds
  HALF_OPEN → CLOSED  after success_threshold consecutive probe successes
  HALF_OPEN → OPEN    on probe failure

Thread-safe via asyncio.Lock.

Usage:
  cb = CircuitBreaker("deepgram-stt", failure_threshold=5, reset_timeout_s=30)
  result = await cb.call(deepgram_client.transcribe, audio)
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Awaitable, Callable, TypeVar

log = logging.getLogger(__name__)

T = TypeVar("T")


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitOpenError(Exception):
    """Raised when a call is attempted while the circuit is OPEN."""

    def __init__(self, name: str) -> None:
        super().__init__(f"Circuit '{name}' is OPEN — call rejected")
        self.circuit_name = name


@dataclass
class CircuitBreaker:
    """Fault-isolating circuit breaker for async callables."""

    name: str
    failure_threshold: int = 5
    reset_timeout_s: float = 60.0
    success_threshold: int = 2  # consecutive successes needed to close from half-open

    _state: CircuitState = field(default=CircuitState.CLOSED, init=False, repr=False)
    _failures: int = field(default=0, init=False, repr=False)
    _half_open_successes: int = field(default=0, init=False, repr=False)
    _opened_at: float = field(default=0.0, init=False, repr=False)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, init=False, repr=False)

    @property
    def state(self) -> CircuitState:
        return self._state

    @property
    def is_open(self) -> bool:
        return self._state == CircuitState.OPEN

    async def call(self, fn: Callable[..., Awaitable[T]], *args: Any, **kwargs: Any) -> T:
        """Invoke `fn` through the circuit breaker.

        Raises `CircuitOpenError` if the circuit is OPEN and the reset timeout
        has not elapsed. Otherwise forwards to `fn(*args, **kwargs)`.
        """
        async with self._lock:
            if self._state == CircuitState.OPEN:
                if time.monotonic() - self._opened_at < self.reset_timeout_s:
                    raise CircuitOpenError(self.name)
                # Probe time — transition to HALF_OPEN
                log.info("circuit '%s': OPEN → HALF_OPEN (probing)", self.name)
                self._state = CircuitState.HALF_OPEN
                self._half_open_successes = 0

        try:
            result: T = await fn(*args, **kwargs)
        except Exception:
            await self._on_failure()
            raise
        else:
            await self._on_success()
            return result

    async def _on_success(self) -> None:
        async with self._lock:
            if self._state == CircuitState.HALF_OPEN:
                self._half_open_successes += 1
                if self._half_open_successes >= self.success_threshold:
                    log.info("circuit '%s': HALF_OPEN → CLOSED", self.name)
                    self._state = CircuitState.CLOSED
                    self._failures = 0
            elif self._state == CircuitState.CLOSED:
                self._failures = 0  # reset on success

    async def _on_failure(self) -> None:
        async with self._lock:
            if self._state == CircuitState.HALF_OPEN:
                log.warning("circuit '%s': HALF_OPEN → OPEN (probe failed)", self.name)
                self._state = CircuitState.OPEN
                self._opened_at = time.monotonic()
                return

            self._failures += 1
            log.debug("circuit '%s': failure %d/%d", self.name, self._failures, self.failure_threshold)
            if self._failures >= self.failure_threshold:
                log.error("circuit '%s': CLOSED → OPEN (%d failures)", self.name, self._failures)
                self._state = CircuitState.OPEN
                self._opened_at = time.monotonic()

    def reset(self) -> None:
        """Force circuit to CLOSED — for testing and manual recovery only."""
        self._state = CircuitState.CLOSED
        self._failures = 0
        self._half_open_successes = 0
        self._opened_at = 0.0
