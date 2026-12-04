# Tellr — Runbook

> Every alert rule must link to a section here. Keep this current.

## Local Development

### Start dev environment
```bash
make dev          # docker compose up --build --wait
make dev-down     # stop + remove volumes
```

### Prerequisites
- Docker ≥ 24 and Docker Compose v2
- Go 1.23+
- Python 3.12+ and uv (`pip install uv` or `brew install uv`)
- Node 22+ and npm
- gitleaks (`brew install gitleaks` or https://github.com/gitleaks/gitleaks)
- golangci-lint (`brew install golangci-lint`)

### First-time setup
```bash
cp .env.example .env     # fill in real values as needed
make dev
make gate M=0            # validate the foundation
```

## Gate Tests

### Running gates
```bash
make gate M=0   # run all M0 gate tests
make gate M=2   # run cumulative M0 + M1 + M2 gate tests
```
Gate tests live in `tests/gates/m<n>/`. Each milestone must pass before the next begins.
Gate reports are written to `docs/gates/M<n>.md`.

### Gate runner exits non-zero on:
- Any test failure
- Any test skip (skips are not permitted in gate tests)

## Secrets Management

- Never commit `.env` or any file with real credentials.
- In development: secrets go in `.env` (gitignored).
- In production: secrets go in AWS Secrets Manager; services read them at startup via
  the secrets manager client.
- Run `make lint` (which includes gitleaks) before every commit.

## Service Health Checks

| Service | URL | Expected |
|---|---|---|
| Postgres | `pg_isready -U tellr` | `accepting connections` |
| Redis | `redis-cli ping` | `PONG` |
| NATS | `http://localhost:8222/healthz` | `{"status":"ok"}` |
| MinIO | `http://localhost:9000/minio/health/live` | 200 |
| OTel Collector | `http://localhost:13133` | 200 |
| Tempo | `http://localhost:3200/ready` | `ready` |
| Prometheus | `http://localhost:9090/-/healthy` | 200 |
| Grafana | `http://localhost:3000/api/health` | `{"database":"ok"}` |
| Langfuse | `http://localhost:3001/api/public/health` | 200 |

## Common Issues

### `make gate M=0` fails on `test_otel_pipeline`
OTel collector or Tempo may not be ready. Check:
```bash
docker compose logs otel-collector
docker compose logs tempo
```
Tempo can take up to 30 s to become ready after container start.

### `make gate M=0` fails on `test_no_secrets`
Either gitleaks found something, or an env var in source code is missing from `.env.example`.
- For gitleaks: check the gitleaks output for the offending file/line.
- For missing var: add the variable to `.env.example` with a safe placeholder value.

### MinIO buckets not created
The `minio-init` container may have failed. Re-run:
```bash
docker compose up minio-init
```

### Langfuse not healthy after 2 minutes
Langfuse v2 runs migrations on startup. Check:
```bash
docker compose logs langfuse
```
If migrations are failing, verify `POSTGRES_DSN` and that the `langfuse` database was created
by `infra/postgres/init/01-extensions.sql`.

## Alerts and Incident Response

### Latency Alert: `tellr_e2e_p95_ms > 2000`

**SLO:** p95 end-of-utterance → tip visible ≤ 2000 ms (AGENTS.md §5)

**Investigation steps:**
1. Check which stage is slow: `services/coach` OTel spans — `stt_latency_ms`, `llm_latency_ms`, `publish_latency_ms`
2. Deepgram slow: check Deepgram status page; `DeepgramSTT` circuit breaker may be half-open
3. LLM slow: check Anthropic API status; `AnthropicLLM` has 30 s timeout; `COACH_FALLBACK_MODEL` may be in use
4. Redis slow: check Redis replication lag, memory usage

**Resolution:** Force `CircuitBreaker.reset()` on the affected provider via admin API; redeploy worker if circuit is stuck open.

---

### Error Alert: `coach_error_rate_5m > 0.01`

**Investigation steps:**
1. Check structured logs: `docker compose logs coach | jq 'select(.level == "error")'`
2. Check LLM tool_use failures: `tip.show == false` with `confidence == 0.0`
3. Verify `COACH_MODEL` env var is set correctly

---

### Circuit Breaker Alert: `circuit_breaker_state{state="open"} == 1`

When a circuit breaker is open, all tips for that provider are suppressed.

**Investigation steps:**
1. Check which provider tripped: `circuit_name` label in the metric
2. Check provider status page (Deepgram / Anthropic)
3. The circuit will probe after `reset_timeout_s` automatically; monitor half-open transitions

---

### Tenant Isolation Alert: `cross_tenant_query_detected > 0`

**This is a critical security alert.** A Redis key or database query without a tenant filter was detected.

**Immediate steps:**
1. Page on-call engineer immediately
2. Check audit log for affected tenant_id values
3. Identify the missing `app.tenant_id` session variable in the offending query
4. Roll back the deployment if the commit introduced the regression

---

## Graceful Shutdown and Deployment

The `services/coach` worker handles `SIGTERM` by draining active calls:
1. Stops accepting new calls from NATS
2. Waits up to 30 s for in-flight calls to complete
3. Flushes Redis and closes connections

Deploy with rolling update (ECS task replacement) to avoid dropping active calls.

## Circuit Breaker Thresholds

| Provider | failure_threshold | reset_timeout_s | success_threshold |
|---|---|---|---|
| Deepgram STT | 5 | 30 | 2 |
| Anthropic LLM | 5 | 30 | 2 |
| Redis Publisher | 10 | 10 | 1 |

## Eval and Quality Gates

```bash
make eval                # full eval suite → evals/reports/<timestamp>.json
make replay CALL=evals/datasets/calls/golden_001  # one call
make load N=50           # load test, reports p50/p95/p99
make chaos               # chaos test with injected provider failures
make gate M=8            # cumulative gate for all milestones
```

Eval thresholds (see `evals/thresholds.yaml`):
- Tip precision ≥ 0.85
- Moment recall ≥ 0.60
- False tip rate ≤ 1 per 10 min
- Stale tip rate ≤ 2%
- p95 end-to-end latency ≤ 2000 ms
