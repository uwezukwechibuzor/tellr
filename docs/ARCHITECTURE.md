# Tellr — Architecture

> Living document. Update when a significant decision changes the shape of the system.
> See `docs/adr/` for the decision trail.

## Overview

Tellr is a multi-tenant, real-time AI sales coach. A bot joins a sales call,
streams audio, transcribes it live, detects coaching moments, and pushes a
short tip to the rep's screen within ~2 seconds of the customer finishing their
sentence. Post-call: summary, scorecard, CRM sync.

## Component Map

```
Meeting (Zoom / Google Meet / Teams)
   │  Recall.ai bot (v1)  ─┐           LiveKit room (v2: future)
   ▼                        ▼
┌──────────────────────────────────────────────────────────────┐
│ services/coach  (Python 3.12, asyncio)                        │
│  AudioSource ──► STT (Deepgram streaming, diarized)          │
│         ──► Transcript buffer (per call, speaker-tagged)     │
│         ──► Trigger engine (rules → classifier)              │
│         ──► Coach LLM (structured output, streamed)          │
│         ──► Publisher  (Redis pub/sub: t:{tid}:call:{id}:tips│
└──────────────────────────────────────────────────────────────┘
          │ Redis pub/sub                     │ events → NATS
          ▼                                   ▼
┌───────────────────────┐       ┌──────────────────────────────┐
│ services/gateway (Go) │       │ services/workers (Python)     │
│ WebSocket fan-out,    │       │ post-call: summary, scorecard,│
│ auth, resume          │       │ CRM sync, embeddings          │
└───────────────────────┘       └──────────────────────────────┘
          │ WSS                                │
          ▼                                    │
┌───────────────────────┐       ┌──────────────────────────────┐
│ apps/extension (MV3)  │       │ services/api (Go)             │
│ side-panel tip overlay│       │ REST: auth, tenants, calls,   │
└───────────────────────┘       │ playbooks, webhooks, audit    │
┌───────────────────────┐       └──────────────────────────────┘
│ apps/web (Next.js 15) │  admin, playbook upload, call history
└───────────────────────┘
```

## Key Abstractions

| Abstraction | Implementations |
|---|---|
| `AudioSource` | `RecallAudioSource` (v1), `LiveKitAudioSource` (v2), `FileAudioSource` (tests) |
| `STTProvider` | `DeepgramSTT` (primary), `AssemblyAISTT` (fallback), `ScriptedSTT` (tests) |
| `LLMProvider` | Thin wrapper: timeout, retry-once, fallback model, cost accounting |
| `Clock` | Injected; `RealClock` in prod, `FakeClock` in tests for deterministic replay |

## Data Storage

| Store | Use |
|---|---|
| Postgres 16 + pgvector | Primary data, embeddings. RLS per tenant. |
| Redis 7 | Pub/sub for tips; gateway resume stream; call-state cache |
| S3 (MinIO dev / AWS prod) | Audio, transcripts; SSE-KMS; per-tenant retention |
| NATS JetStream | Durable event bus for post-call jobs |

## Tenancy

- Every table has `tenant_id UUID NOT NULL`.
- Row-Level Security (RLS) is ON for all tenant tables; services set `app.tenant_id` per transaction.
- Redis keys: `t:{tenant_id}:*`. S3 prefix: `tenants/{tenant_id}/`.
- pgvector searches always filter by `tenant_id` (enforced at repository layer + gate test).

## Latency Budget (p95)

| Stage | Budget |
|---|---|
| Audio → STT final | ≤ 400 ms after end of speech |
| Trigger decision | ≤ 50 ms (rules) / ≤ 150 ms (classifier) |
| LLM first token | ≤ 700 ms |
| LLM complete | ≤ 1 100 ms |
| Redis → gateway → render | ≤ 150 ms |
| **End-to-end** | **≤ 2 000 ms** |

Every stage emits an OTel span with `call_id`, `tenant_id`, `utterance_id`.

## Security

- Secrets via env / AWS Secrets Manager only. Never in git.
- Auth: OIDC (WorkOS) for web; short-lived JWTs (≤15 min, call-scoped) for extension WS.
- TLS everywhere. Encryption at rest (SSE-KMS on S3, encrypted EBS).
- Audit log for all admin actions.
- gitleaks in CI; Dependabot for dependency scanning.
- Payload size limits on all inbound routes; webhook signature verification.

## Observability

- OpenTelemetry → collector → Tempo (traces), Prometheus (metrics).
- Langfuse for LLM prompt tracing and cost tracking.
- Structured JSON logs (never log full transcripts at INFO in production).
- Grafana dashboards for latency, tip rates, error rates per tenant.

## Extension Permissions

Chrome MV3 extension requests only:
- `storage` (persist auth token)
- `tabs` (detect active Meet/Zoom/Teams tab)
- `sidePanel` (show coaching panel)
- `identity` (OIDC sign-in)
- `host_permissions`: `meet.google.com`, `zoom.us`, `teams.microsoft.com`

No `<all_urls>`, no `webRequest` with blocking.
