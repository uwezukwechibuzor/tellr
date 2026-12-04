# ADR 0001 — Technology Stack

**Date:** 2026-12-04
**Status:** Accepted

## Context

Tellr requires a real-time, low-latency AI pipeline with strong multi-tenant isolation,
a web admin, and a Chrome extension. We need boring, well-proven choices that hold up
under enterprise security review and are maintainable by a small team.

## Decision

| Layer | Choice | Alternatives considered |
|---|---|---|
| API service | Go 1.23 + chi + sqlc + golang-migrate | Node/Express, Rust |
| Gateway (WebSocket) | Go 1.23 + nhooyr.io/websocket | Node ws, C++ |
| Coach pipeline | Python 3.12, asyncio, pydantic v2, uv | Node.js, Rust |
| Post-call workers | Python 3.12, asyncio, uv | Go |
| Web admin | Next.js 15, TypeScript, Tailwind, shadcn/ui | Remix, SvelteKit |
| Chrome extension | MV3, TypeScript, Vite | Plain JS |
| Primary DB | Postgres 16 + pgvector | MySQL, MongoDB |
| Cache / pub-sub | Redis 7 | Kafka, RabbitMQ |
| Event bus | NATS JetStream | Kafka, SQS |
| Object storage | S3 (MinIO in dev) | GCS, R2 |
| STT | Deepgram streaming (primary), AssemblyAI (fallback) | Google STT, AWS Transcribe |
| LLM | Anthropic Claude (via SDK) with fallback model | OpenAI, Gemini |
| Auth | WorkOS (OIDC) | Auth0, Cognito |
| Bot platform | Recall.ai v1 | LiveKit (v2 roadmap) |
| Observability | OpenTelemetry → Tempo + Prometheus + Grafana | Datadog, New Relic |
| LLM tracing | Langfuse | LangSmith, Helicone |
| Package manager (Python) | uv | Poetry, pip |
| IaC | Terraform (AWS) | Pulumi, CDK |

## Rationale

- **Go for API/gateway**: predictable memory, easy concurrency, strong typing, fast startup for
  Fargate cold starts. sqlc avoids ORM magic while keeping queries type-safe.
- **Python for coach/workers**: asyncio fits the streaming pipeline; pydantic v2 gives fast
  validation of LLM outputs; the ML/NLP ecosystem is Python-native.
- **Postgres + pgvector**: avoids a separate vector DB; RLS handles multi-tenancy natively.
- **Redis**: proven for pub/sub at this scale; stream feature handles gateway resume.
- **NATS**: lightweight, JetStream gives durability without Kafka complexity.
- **Recall.ai**: fastest path to Zoom/Meet/Teams audio without native integrations.

## Consequences

- Two backend languages (Go, Python) — teams need fluency in both.
- Must maintain JSON-Schema contracts as the cross-language API boundary.
- Langfuse v2 used for M0; upgrade to v3 (ClickHouse) tracked in ADR 0003.
