# AGENTS.md — Live Sales Coach

> Single source of truth for any coding agent (Claude Code, Codex, Cursor, etc.) working in this repo.
> Product name: **Tellr**.

## 1. What we are building

A real-time AI sales coach. A bot joins a sales call (Zoom / Google Meet / Teams), streams the
audio, transcribes it live, detects coaching moments (objections, pricing questions, competitor
mentions, missed discovery questions), and pushes a short, glanceable tip to the sales rep's
screen **within ~2 seconds** of the customer finishing the sentence. The customer never sees it.
After the call: summary, next steps, scorecard, CRM sync.

It is a multi-tenant B2B SaaS. Every design decision must hold up for many companies, many
concurrent calls, and enterprise security review.

### Non-negotiable product properties
1. **Fast:** p95 end-of-utterance → tip rendered ≤ 2.0 s.
2. **Quiet:** a wrong tip is worse than no tip. Precision over recall. Max 1 tip per 20 s by default.
3. **Never breaks the call:** any failure degrades to "no tips", never a crashed overlay or a dropped bot.
4. **Tenant-isolated:** no query, cache key, vector search, log line or prompt may mix tenants.
5. **Consent-aware:** the bot is visibly named, announces itself in meeting chat, and respects per-tenant recording/consent settings.

## 2. Architecture

```
Meeting (Zoom/Meet/Teams)
   │  Recall.ai bot (v1)  ─┐            LiveKit room (v2: desktop capture / dialer)
   ▼                       ▼                         │
┌──────────────────────────────────────────────────────┐
│ services/coach  (Python 3.12, asyncio)               │
│  AudioSource ─► STT (Deepgram stream, diarized)       │
│      ─► Transcript buffer (per call, speaker-tagged)  │
│      ─► Trigger engine (rules → classifier)           │
│      ─► Coach LLM (structured output, streamed)       │
│      ─► Publisher (Redis pub/sub: call:{id}:tips)     │
└──────────────────────────────────────────────────────┘
          │ Redis pub/sub                   │ events → NATS/SQS
          ▼                                 ▼
┌─────────────────────────┐     ┌───────────────────────────┐
│ services/gateway (Go)   │     │ services/workers (Python)  │
│ WebSocket fan-out, auth │     │ post-call: summary, score, │
└─────────────────────────┘     │ CRM sync, embeddings       │
          │ WSS                  └───────────────────────────┘
          ▼
┌─────────────────────────┐     ┌───────────────────────────┐
│ apps/extension (TS, MV3)│     │ services/api (Go)          │
│ side-panel tip overlay  │     │ REST: auth, tenants, calls,│
└─────────────────────────┘     │ playbooks, webhooks        │
┌─────────────────────────┐     └───────────────────────────┘
│ apps/web (Next.js)      │  admin, playbook upload, call history, evals viewer
└─────────────────────────┘
Postgres 16 + pgvector (RLS per tenant) · Redis 7 · S3 (audio/transcripts) · OpenTelemetry
```

### Key abstractions (do not bypass)
- `AudioSource` (coach): `RecallAudioSource` (v1), `LiveKitAudioSource` (v2), `FileAudioSource` (tests/replay). The pipeline must not know which one it has.
- `STTProvider`: `DeepgramSTT` (primary), `AssemblyAISTT` (fallback), `ScriptedSTT` (tests).
- `LLMProvider`: thin wrapper over vendor SDKs with timeout, retry-once, fallback model, token/cost accounting. No agent framework on the hot path.
- `Clock`: injected everywhere timing matters, so replay tests are deterministic.

## 3. Repo layout

```
apps/web/            Next.js 15, TypeScript, Tailwind, shadcn/ui
apps/extension/      Chrome MV3 extension, TypeScript, Vite, side panel UI
services/api/        Go 1.23, chi, sqlc, golang-migrate
services/gateway/    Go 1.23, WebSocket fan-out (nhooyr.io/websocket or coder/websocket)
services/coach/      Python 3.12, uv, asyncio, pydantic v2
services/workers/    Python 3.12, uv, post-call jobs
packages/contracts/  JSON Schemas for every cross-service message → codegen for Go/Python/TS
evals/               datasets/, replay harness, scorers, reports/
infra/               docker-compose (local), Terraform (AWS), Helm/ECS task defs
docs/                ARCHITECTURE.md, ADRs (docs/adr/NNNN-title.md), RUNBOOK.md
```

## 4. Commands

```bash
make dev            # docker-compose up: postgres, redis, nats, all services, hot reload
make test           # all unit tests, all languages
make lint           # ruff + pyright, golangci-lint, eslint + tsc --noEmit
make contracts      # regenerate types from packages/contracts
make migrate        # apply DB migrations
make replay CALL=evals/datasets/calls/<id>   # run one recorded call through the full pipeline
make eval           # full eval suite → evals/reports/<timestamp>.json + markdown summary
make load N=50      # N concurrent replayed calls, reports p50/p95/p99 per stage
make chaos          # replay with injected provider failures/latency
make gate M=<n>     # run the gate tests for milestones 0..n (cumulative) → docs/gates/M<n>.md
```
Every command must work on a fresh clone with only Docker, uv, Go, and Node 22 installed.

## 5. Latency budget (p95, enforced by `make load` in CI)

| Stage | Budget |
|---|---|
| Audio frame → STT final for utterance | ≤ 400 ms after end of speech |
| Trigger decision | ≤ 50 ms (rules) / ≤ 150 ms (classifier) |
| LLM first token | ≤ 700 ms |
| LLM complete (tip ≤ 25 words) | ≤ 1100 ms |
| Redis → gateway → client render | ≤ 150 ms |
| **End of utterance → tip visible** | **≤ 2000 ms** |

Every stage emits an OpenTelemetry span with `call_id`, `tenant_id`, `utterance_id`. If a change
moves any p95 by >10 %, the PR must say why.

## 6. Coaching logic rules
- Trigger engine runs on **customer** utterances (and rep utterances only for talk-ratio/monologue rules).
- Stage 1: deterministic rules from the tenant playbook (keywords, regex, competitor list, pricing terms). Stage 2: small classifier (intent labels: `objection_price`, `objection_timing`, `competitor`, `pricing_question`, `buying_signal`, `confusion`, `none`). LLM is called **only** when a trigger fires.
- Coach LLM gets: tenant playbook snippet (preloaded at call start), last ~90 s of transcript, trigger label. Returns JSON validated by pydantic:
  `{ "show": bool, "tip": str (≤25 words), "label": str, "confidence": float, "playbook_ref": str|null }`
- Drop the tip if `show=false`, `confidence < tenant.threshold` (default 0.7), it duplicates a tip from the last 120 s, cooldown not elapsed, or it arrives > 4 s after the utterance ended (stale).
- Prompts live in `services/coach/prompts/*.md`, versioned, with the version recorded on every tip. Never inline prompts in code.
- Use prompt caching for the static system + playbook prefix.
- Model names come from config (`COACH_MODEL`, `COACH_FALLBACK_MODEL`), never hardcoded.

## 7. Data and tenancy
- Every table has `tenant_id uuid not null`. Postgres Row-Level Security is ON for all tenant tables; services set `app.tenant_id` per connection/transaction.
- Redis keys and pub/sub channels are prefixed `t:{tenant_id}:`.
- pgvector searches always filter by `tenant_id` (enforced in the repository layer + a test).
- Core tables: `tenants, users, memberships, integrations, playbooks, playbook_chunks(embedding vector), calls, participants, utterances, triggers, tips, tip_feedback, call_summaries, audit_log`.
- Audio and transcripts in S3 under `tenants/{tenant_id}/calls/{call_id}/`, SSE-KMS, lifecycle per tenant retention setting.
- PII redaction (emails, phone numbers, card-like numbers) before transcripts are persisted or sent to post-call LLMs, configurable per tenant.

## 8. Reliability rules
- Every external call has a timeout, and STT/LLM have circuit breakers + fallback providers.
- Coach worker: one asyncio task group per call; a crash in one call must never affect another. Cap concurrent calls per worker (`MAX_CALLS_PER_WORKER`); scale horizontally.
- Gateway: clients auto-reconnect with backoff and resume from last tip id (tips buffered 60 s in Redis stream).
- Idempotent webhook handling (Recall, CRM) using event ids.
- Graceful shutdown: drain calls or hand them off; never kill a live call on deploy.

## 9. Security
- Secrets only via environment / AWS Secrets Manager. Never commit `.env`; `.env.example` lists every variable.
- Auth: OIDC (WorkOS or Auth0) for web; short-lived signed tokens (≤15 min, call-scoped) for extension WebSocket.
- TLS everywhere; encryption at rest; least-privilege IAM; audit log for admin actions and data exports.
- Validate and size-limit every inbound payload; webhooks verify signatures.
- Dependency scanning (Dependabot/Renovate), `gitleaks` in CI.

## 10. Testing — definition of done for any change
1. Unit tests for new logic (pytest / go test / vitest). Pure functions preferred.
2. If it touches the hot path: `make replay` on the 3 golden calls passes and `make load N=20` is within budget.
3. If it touches prompts, triggers or models: `make eval` — no metric may regress beyond tolerance (see `evals/thresholds.yaml`): tip precision ≥ 0.85, moment recall ≥ 0.60, false-tip rate ≤ 1 per 10 min, stale-tip rate ≤ 2 %.
4. If it touches tenancy or auth: the cross-tenant isolation test suite passes.
5. Lint + typecheck clean. No `any`, no `# type: ignore` without a comment explaining why.
6. Docs updated (ARCHITECTURE.md, ADR for any significant decision, RUNBOOK.md for new alerts).

## 11. Milestone gates (hard rule)
- Work is split into milestones (see BUILD_PROMPT.md). Each milestone has **gate tests** in `tests/gates/m<n>/`.
- `make gate M=<n>` runs the gate tests for **every milestone from 0 to n**, so earlier milestones can never silently break.
- **No work on milestone n+1 may begin until `make gate M=<n>` passes with zero failures and zero skipped tests.**
- The gate report (`docs/gates/M<n>.md`: commit hash, date, each test with pass/fail, latency and eval numbers) is committed, and its summary is copied into `docs/PROGRESS.md`.
- If a gate test fails, fix the code. Never delete, skip, loosen or mark a gate test as flaky to get past a gate. If a gate test itself is wrong, stop and explain why before changing it.
- CI runs `make gate M=<latest completed milestone>` on every PR.

## 12. Working rules for agents
- **Do not guess third-party APIs.** For Recall.ai, Deepgram, LiveKit, Anthropic/OpenAI, Chrome MV3, HubSpot/Salesforce: read the current official docs before writing integration code, and note the doc URL in a comment at the integration boundary.
- Keep changes small and reviewable; one milestone sub-task per PR.
- Never weaken a test, threshold, or latency budget to make CI pass. Fix the code or stop and explain.
- Never put secrets, real customer audio, or real transcripts in the repo. Test data under `evals/datasets` must be synthetic or explicitly licensed.
- Prefer boring, well-known libraries. Ask before adding a new language, database, or framework.
- When a decision is ambiguous, write a short ADR with options and the choice, then proceed.
- Log structured JSON only; never log full transcripts or tips at INFO in production (use DEBUG + redaction).
