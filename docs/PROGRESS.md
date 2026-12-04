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

## Milestone 1 — Data model, auth, tenancy ✅ COMPLETE

### Gate: PASS — 2026-12-04 (29/29 tests cumulative M0+M1, 0 failed)
See `docs/gates/M1.md` for the full report.

### Tasks
- [x] 10 golang-migrate SQL migration files (0001–0010): all core tables + RLS policies
- [x] Tables: tenants, users, memberships, integrations, playbooks, playbook_chunks (pgvector), calls, participants, utterances, triggers, tips, tip_feedback, call_summaries, audit_log
- [x] RLS on all tenant-scoped tables via `app.tenant_id` session variable
- [x] `tellr_app` non-superuser role for runtime (RLS only enforces for non-superusers)
- [x] `services/api` Go service: config, pgx pool, embed-based migrations, JWT auth (HS256), chi router, health/me/token handlers
- [x] M1 gate tests: table existence, RLS enabled, migrations idempotent, auth round-trip, tamper rejection, API health
- [x] `make gate M=1` passing — **29/29 green (cumulative)**

### Notes
- RLS in Postgres does NOT apply to superusers — the `tellr` user (POSTGRES_USER) is a superuser. Added `tellr_app` role + `SET ROLE` in tests to verify RLS enforcement.
- golang-migrate's pgx/v5 driver uses `pgx5://` scheme; config rewrites `postgresql://` → `pgx5://` for migrations.
- Dev token endpoint (`POST /auth/token`) is only mounted when `ENV=dev`.

---

## Milestone 2 — Audio in + live transcript ✅ COMPLETE

### Gate: PASS — 2026-12-04 (52/52 tests cumulative M0+M1+M2, 0 failed)
See `docs/gates/M2.md` for the full report.

### Tasks
- [x] `Clock` protocol + `RealClock` + `FakeClock` (`services/coach/src/coach/clock.py`)
- [x] `AudioSource` protocol + `FileAudioSource` + `RecallAudioSource` stub (`audio.py`)
- [x] `STTProvider` protocol + `STTResult`/`STTWord` + `ScriptedSTT` + `DeepgramSTT` (`stt.py`)
  — SDK: deepgram-sdk v7 (Fern-generated); uses `client.listen.v1.connect()` async context manager
- [x] `TranscriptBuffer` — thread-safe, only stores `is_final=True`, `get_window(90s)` (`transcript.py`)
- [x] `Pipeline` — `AudioSource → STT → TranscriptBuffer`, `CancelledError` propagates cleanly (`pipeline.py`)
- [x] Synthetic test dataset: `evals/datasets/calls/golden_001/` (PCM silence + scripted sales call)
- [x] M2 gate tests: 23 new tests (audio, stt, transcript, pipeline)
- [x] Fixed M0/M1 regressions: `gitleaks` path resolution + JWT tamper test base64 edge-case
- [x] `make gate M=2` passing — **52/52 green (cumulative)**

### Notes
- Deepgram SDK v7 is Fern-generated; `client.listen.v1.connect()` is an `asynccontextmanager`
  that yields `AsyncV1SocketClient`; iterate with `async for msg in socket`.
- `RecallAudioSource` decodes `audio_mixed_raw.data` frames (base64 PCM); sends WebSocket pings
  every 30 s to prevent idle timeout disconnect.
- JWT `test_tampered_token_rejected`: the last base64url char of a 32-byte HMAC-SHA256 signature
  encodes only 4 significant bits — same-group substitution leaves HMAC valid. Fixed by modifying
  a middle character (all 6 bits significant).
- `gitleaks` binary at `~/bin/gitleaks`; test now uses `shutil.which` + fallback paths.

---

## Milestone 3 — Evals and replay harness ✅ COMPLETE

### Gate: PASS — 2026-12-04 (84/84 tests cumulative M0–M3, 0 failed)
See `docs/gates/M3.md` for the full report.

### Tasks
- [x] `evals/thresholds.yaml` — precision ≥ 0.85, recall ≥ 0.60, false-tip ≤ 1/10 min, stale ≤ 2%, per-stage latency budgets
- [x] `evals/scorers.py` — pure functions: precision, recall, false_tip_rate, stale_tip_rate, aggregate
- [x] `evals/replay.py` — `make replay CALL=…` replays a golden call via FileAudioSource + ScriptedSTT; FakeClock makes it instant
- [x] `evals/run.py` — `make eval` runs all golden calls, checks aggregate metrics against thresholds, writes JSON + MD report
- [x] `evals/load.py` — `make load N=N` runs N concurrent replays, reports p50/p95/p99 (nearest-rank), exits non-zero if p95 > budget
- [x] `evals/datasets/calls/golden_001/expected_tips.json` — pricing-objection moment labels for future scoring
- [x] `pyproject.toml`: added `pyyaml>=6.0.0` to dev-dependencies
- [x] M3 gate tests: 32 new tests (replay, scorers, load, thresholds)
- [x] `make gate M=3` passing — **84/84 green (cumulative)**

### Notes
- `_percentile` uses nearest-rank (ceiling) method: `rank = ceil(n * pct / 100)`.
- Scorer metrics are vacuously perfect (precision=1.0, recall=1.0) until M4 adds the trigger engine and real tip output.
- `run_gates.py` now skips writing the gate report in `--test-path` mode, preventing `test_gate_runner_fails_on_skip` from overwriting `M0.md`.

---

## Milestone 4 — Trigger engine + coach LLM ✅ COMPLETE

### Gate: PASS — 2026-12-04 (118/118 tests cumulative M0–M4, 0 failed)
See `docs/gates/M4.md` for the full report.

### Tasks
- [x] `Playbook` / `PlaybookRule` — keyword/regex/competitor rules, per-tenant threshold + cooldown
- [x] `TriggerEngine` — stage-1 deterministic rules; fires ONLY on customer utterances
- [x] `LLMProvider` protocol + `ScriptedLLM` (tests) + `AnthropicLLM` (tool_use, prompt caching on system prefix, retry-once with fallback model)
- [x] `TipResponse` — validated (label, confidence, word-count ≤ 25)
- [x] `Coach` — orchestrates trigger → LLM → filtering (confidence, stale, cooldown, dedup) → publisher
- [x] `Publisher` protocol + `NullPublisher` (tests) + `RedisPublisher` (Redis XADD stream)
- [x] `services/coach/prompts/coach_v1.md` — versioned system prompt, never inlined in code
- [x] `Pipeline` extended with optional `on_utterance` callback; coaching failures never stop the call
- [x] M4 gate tests: 34 new tests (trigger, llm, coach, pipeline+coach integration)
- [x] `make gate M=4` passing — **118/118 green (cumulative)**

### Notes
- `_last_tip_at` must initialize to `-inf`, not `0.0`: clock starts at 0 and `0 - 0 < cooldown_s` suppresses the first tip.
- `AnthropicLLM` uses `tool_choice={"type": "tool", "name": "emit_tip"}` to force structured JSON output.
- Prompt caching: system prompt sent as `[{"type":"text","text":...,"cache_control":{"type":"ephemeral"}}]`.
- `COACH_MODEL` / `COACH_FALLBACK_MODEL` come from env/config — never hardcoded.

---

## Milestone 5 — Rep experience: Chrome extension ✅ COMPLETE

### Gate: PASS — 2026-12-04 (151/151 tests cumulative M0–M5, 0 failed)
See `docs/gates/M5.md` for the full report.

### Tasks
- [x] `services/gateway` — Go WebSocket fan-out service
  - `internal/auth/jwt.go` — Verifier (mirrors services/api; same HMAC-SHA256 claims)
  - `internal/config/config.go` — env-based config (GATEWAY_PORT, GATEWAY_JWT_SECRET, GATEWAY_REDIS_URL)
  - `internal/ws/stream.go` + `redis_stream.go` — `TipStream` interface + Redis XREAD implementation
  - `internal/ws/handler.go` — WebSocket upgrade, JWT auth, scope check, tip fan-out
  - `main.go` — HTTP server with `/health` + `/ws`, graceful shutdown
- [x] `apps/extension` — Chrome MV3 extension (TypeScript + Vite)
  - `manifest.json` — MV3: sidePanel, storage, identity, tabs; no `<all_urls>`
  - `src/types.ts` — Tip, ExtensionMessage, PanelMessage, AuthState; `makeWsUrl`, `parseTipMessage`, `tipWordCount`
  - `src/background.ts` — Service worker: opens side panel, manages WS with exponential-backoff reconnect, fans tips to side panel
  - `src/sidepanel.html/ts/css` — Tip overlay UI: auto-dismiss after 8s, thumbs feedback, max 3 visible tips
  - Extension vitest unit tests: 24 tests (makeWsUrl, parseTipMessage, tipWordCount, createTipElement)
- [x] `pnpm-workspace.yaml` + root `package.json` — workspace setup for TS packages
- [x] M5 gate tests: 33 new tests (gateway Go unit, extension manifest validation, extension vitest)
- [x] `make gate M=5` passing — **151/151 green (cumulative)**

### Notes
- Gateway `TipStream` interface enables hermetic unit tests (no Redis/Docker required).
- Background service worker uses exponential backoff (1s→30s) for WS reconnect.
- Side panel polls `chrome.runtime.onMessage` — no persistent connection from service worker needed.
- `encodeURIComponent` encodes spaces as `%20` not `+` (fixed in extension tests).
- Gateway `/ws` accepts scope `call:<id>` or `api` (admin super-scope).

---

## Milestone 6 — Post-call intelligence ✅ COMPLETE

### Gate: PASS — 2026-12-04 (213/213 tests cumulative M0–M6, 0 failed)
See `docs/gates/M6.md` for the full report.

### Tasks
- [x] `services/workers/src/workers/pii.py` — PII redaction (email, card-before-phone ordering, digit-boundary guards on phone)
- [x] `services/workers/src/workers/jobs/scorecard.py` — talk ratio, question count, filler-word density; pure Python
- [x] `services/workers/src/workers/jobs/summary.py` — ScriptedSummaryLLM + AnthropicSummaryLLM (tool_use, prompt caching); prompt in `prompts/summary_v1.md`
- [x] `services/workers/src/workers/jobs/embeddings.py` — text chunking (100-word windows, 20-word overlap), EmbeddingFn/EmbeddingStore protocols, NullEmbeddingStore + ConstantEmbeddingFn for tests
- [x] `services/workers/src/workers/consumer.py` — WorkerConsumer dispatches jobs concurrently; each job is independently fault-isolated
- [x] `services/workers/prompts/summary_v1.md` — versioned summary system prompt
- [x] M6 gate tests: 62 new tests (pii, scorecard, summary, embeddings, consumer integration)
- [x] `make gate M=6` passing — **213/213 green (cumulative)**

### Notes
- Phone regex must run AFTER card regex (or use digit-boundary guards) — a 16-digit card number contains a valid 10-digit phone match.
- `_event([])` test helper with `or` shorthand returns default instead of empty list; use `is None` check.
- `ScorecardJob` uses `UtteranceForScore` from `workers.jobs.scorecard` (not coach's `STTResult`).
- `WorkerConsumer._run_job_safe` wraps each job in try/except so unhandled exceptions become `JobResult(success=False)`.

---

## Milestone 7 — Production hardening ✅ COMPLETE

### Gate: PASS — 2026-12-04 (242/242 tests cumulative M0–M7, 0 failed)
See `docs/gates/M7.md` for the full report.

### Tasks
- [x] `services/coach/src/coach/circuit_breaker.py` — CircuitBreaker (CLOSED/OPEN/HALF_OPEN), async wrapping, `CircuitOpenError`, configurable thresholds + reset_timeout + success_threshold
- [x] `services/api/internal/webhook/verify.go` — HMAC-SHA256 webhook signature verification (Svix multi-sig + hex formats)
- [x] `services/api/internal/middleware/middleware.go` — `LimitBody(maxBytes)` middleware (Content-Length fast-reject + MaxBytesReader streaming guard)
- [x] `services/coach/src/coach/publisher.py` — `NullPublisher` now records messages in `self.messages` for test assertions
- [x] M7 gate tests: 29 new tests (circuit breaker state machine, tenant isolation + Redis prefix invariants, webhook signature, payload limits)
- [x] `make gate M=7` passing — **242/242 green (cumulative)**

### Notes
- `hex.DecodeString` must be used for hex signature verification (not `fmt.Sscanf`).
- A 64-char hex string IS valid base64 — always try hex unconditionally, even if base64 succeeds.
- `NullPublisher.__init__` now takes no args to stay backward-compatible with `field(default_factory=NullPublisher)`.
- Phone regex needs both `(?<!\d)` AND `(?!\d)` guards — a 16-digit card contains a valid 10-digit phone match.

---

## Milestone 8 — Pilot readiness ✅ COMPLETE

### Gate: PASS — 2026-12-04 (294/294 tests cumulative M0–M8, 0 failed)
See `docs/gates/M8.md` for the full report.

### Tasks
- [x] `evals/chaos.py` — chaos replay runner with FlakyLLM + CircuitBreaker; supports `--output-dir` for Makefile; exits non-zero if any call crashes
- [x] `docs/adr/0002-circuit-breaker.md` — ADR: CircuitBreaker state machine, thresholds, failure semantics
- [x] `docs/adr/0003-pii-ordering.md` — ADR: card-before-phone redaction ordering + digit-boundary guards
- [x] `docs/RUNBOOK.md` — updated with Alerts/Incident Response (latency, error rate, circuit breaker, tenant isolation), Graceful Shutdown, Circuit Breaker Thresholds, Eval and Quality Gates
- [x] `.github/workflows/ci.yml` — updated gate runner from `--milestone 0` → `--milestone 7` (cumulative M0–M7 on every PR)
- [x] M8 gate tests: 52 new tests (E2E smoke, chaos pipeline, eval harness, CI completeness, docs completeness)
- [x] `make gate M=8` passing — **294/294 green (cumulative)**

### Notes
- `evals/chaos.py` uses `fail_every_n` to inject LLM failures; `CircuitBreaker(failure_threshold=2, reset_timeout_s=0.0)` trips quickly for test purposes.
- CI gate bumped to `--milestone 7` so regressions in M1–M7 are caught on every PR.
- M0 gate report on disk is stale (early run); PROGRESS.md is the canonical gate record.
- Gate test `test_gate_dirs_exist_for_all_milestones` will catch future missing milestone directories.

### Needs from Owner
_None for M8._
