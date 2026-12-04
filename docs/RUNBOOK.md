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

## Alerts (placeholder — populated in M7)

_Alerts and their SLOs will be added here when the production infra is built in M7._
Each alert rule in Prometheus/Grafana must link to a section of this runbook.
