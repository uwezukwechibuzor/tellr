# ADR 0002 — Circuit Breaker for External Provider Calls

**Status:** Accepted  
**Date:** 2026-12-04

## Context

Tellr's hot path calls two external services per utterance: Deepgram (STT) and
Anthropic (LLM). A failure in either cascades: the call receives no tips, the
pipeline stalls, and without isolation the failure can propagate across all
concurrent calls on the same worker.

AGENTS.md §8: "Every external call has a timeout, and STT/LLM have circuit
breakers + fallback providers."

## Decision

Implement a `CircuitBreaker` class in `services/coach/src/coach/circuit_breaker.py`
with the following state machine:

```
CLOSED → (N failures) → OPEN → (timeout elapsed) → HALF_OPEN → (success) → CLOSED
                                                   ↗ (failure)         ↘
                                               OPEN ←────────────────── OPEN
```

**Configuration:**
- `failure_threshold = 5` (opens after 5 consecutive failures)
- `reset_timeout_s = 30.0` (half-open probe after 30 s)
- `success_threshold = 2` (closes after 2 consecutive successes in half-open)

**Failure semantics:**
- When OPEN, calls raise `CircuitOpenError` immediately (no waiting).
- The coach callback catches `CircuitOpenError` and returns `None` (no tip).
- One `CircuitOpenError` per utterance does not affect other calls.

## Alternatives Considered

1. **Global retry with exponential backoff**: simpler but can amplify load on
   failing providers (thundering-herd problem). Rejected.

2. **Per-request timeout only**: necessary but insufficient; doesn't prevent
   subsequent calls from also timing out during provider outages. Rejected as
   standalone.

3. **External circuit breaker (Envoy sidecar)**: overkill for a single-process
   asyncio service. Rejected for M7; revisit in M8+ if deploying multiple workers.

## Consequences

- Each `Coach` instance must hold a `CircuitBreaker` per external provider.
- Chaos tests (`make chaos`) verify the circuit opens under injected failures.
- The `NullPublisher` extension (`.messages` list) enables whitebox testing.
