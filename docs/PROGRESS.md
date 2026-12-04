# Tellr — Build Progress

## Milestone 0 — Foundation ✅ COMPLETE

### Gate: PASS — 2026-12-04 (21/21 tests, 0 failed, 0 skipped)
See `docs/gates/M0.md` for the full report.

### Tasks
- [x] Repo layout per AGENTS.md §3
- [x] `docker-compose.yml`: Postgres 16 + pgvector, Redis 7, NATS, LocalStack S3, OTel collector, Grafana, Tempo, Prometheus, Langfuse
- [x] `packages/contracts`: JSON Schemas + codegen to Go, Python (pydantic v2), TS
- [x] Makefile with every command from AGENTS.md §4
- [x] Gate runner: `make gate M=<n>`
- [x] M0 gate tests (all 21 parametrized — 8 test functions)
- [x] `.env.example` listing every env var
- [x] `docs/ARCHITECTURE.md`, `docs/adr/0001-stack.md`, `docs/RUNBOOK.md` skeletons
- [x] CI (GitHub Actions): lint, typecheck, unit tests, contracts check, gitleaks, gate
- [x] `make gate M=0` passing — **21/21 green**

### Lessons / Notes
- LocalStack must be pinned to `localstack/localstack:3` (not `latest`, which is now pro-only).
- Docker Postgres port mapped to **5433** (not 5432) to avoid conflict with any locally-installed Postgres.
- OTel collector (`otel/opentelemetry-collector-contrib`) is distroless — Docker healthcheck disabled; health checked via HTTP from host.
- Langfuse (Next.js) needs `HOSTNAME=0.0.0.0` and healthcheck on `127.0.0.1` (not `localhost`) due to container DNS quirk.
- LocalStack init script must be `chmod +x`; mounted as `:ro` does not set execute bit in the container.
- `make gate` uses `uv run python` (not bare `python3`) to ensure the venv's pytest is used.
- **Accounts needed from owner**: None for M0 (all local/self-hosted). Credentials required starting M1 (WorkOS/Auth0) and M2 (Deepgram, Recall.ai).

### Needs from Owner
_None for M0._

---

## Milestone 1 — Data model, auth, tenancy (READY TO START)

Gate M0 passed 2026-12-04. Work may begin.

---

## Milestone 2 — Audio in + live transcript (NOT STARTED)
## Milestone 3 — Evals and replay harness (NOT STARTED)
## Milestone 4 — Trigger engine + coach LLM (NOT STARTED)
## Milestone 5 — Rep experience (Chrome extension) (NOT STARTED)
## Milestone 6 — Post-call intelligence (NOT STARTED)
## Milestone 7 — Production hardening (NOT STARTED)
## Milestone 8 — Pilot readiness (NOT STARTED)
