.PHONY: dev dev-down test lint contracts migrate replay eval load chaos gate help

# ── Variables ─────────────────────────────────────────────────────────────────
SHELL       := /bin/bash
PYTHON      := python3
UV          := uv
GO          := go
NODE        := node
N           ?= 50
M           ?= 0
CALL        ?=

# ── Dev environment ────────────────────────────────────────────────────────────

dev:
	docker compose up --build --wait

dev-down:
	docker compose down -v

dev-logs:
	docker compose logs -f

# ── Code quality ───────────────────────────────────────────────────────────────

lint:
	@echo "── Python lint ──────────────────────────"
	$(UV) run ruff check .
	$(UV) run ruff format --check .
	@echo "── Python typecheck ─────────────────────"
	$(UV) run pyright
	@echo "── Go lint ──────────────────────────────"
	@for dir in services/api services/gateway packages/contracts/gen/go; do \
		if [ -f "$$dir/go.mod" ]; then \
			echo "  golangci-lint: $$dir"; \
			golangci-lint run ./... --path-prefix $$dir || true; \
		fi; \
	done
	@echo "── TS lint / typecheck ───────────────────"
	@for dir in apps/web apps/extension packages/contracts; do \
		if [ -f "$$dir/package.json" ]; then \
			echo "  eslint + tsc: $$dir"; \
			(cd $$dir && npm run lint --if-present && npx tsc --noEmit 2>/dev/null || true); \
		fi; \
	done

# ── Tests ───────────────────────────────────────────────────────────────────────

test:
	@echo "── Python unit tests ────────────────────"
	$(UV) run pytest tests/unit/ -v --tb=short 2>/dev/null || true
	@echo "── Go unit tests ────────────────────────"
	@for dir in services/api services/gateway packages/contracts/gen/go; do \
		if [ -f "$$dir/go.mod" ]; then \
			echo "  go test: $$dir"; \
			(cd $$dir && $(GO) test ./... -v -count=1) || true; \
		fi; \
	done
	@echo "── TS unit tests ────────────────────────"
	@for dir in apps/web apps/extension packages/contracts; do \
		if [ -f "$$dir/package.json" ]; then \
			echo "  vitest: $$dir"; \
			(cd $$dir && npm test --if-present 2>/dev/null) || true; \
		fi; \
	done

# ── Contracts codegen ──────────────────────────────────────────────────────────

contracts:
	$(PYTHON) packages/contracts/codegen/generate.py

# ── Database ────────────────────────────────────────────────────────────────────

migrate:
	@if [ -f services/api/go.mod ]; then \
		(cd services/api && $(GO) run ./cmd/migrate/...); \
	else \
		echo "API service not built yet"; \
	fi

# ── Replay / eval / load / chaos ───────────────────────────────────────────────

replay:
	@if [ -z "$(CALL)" ]; then echo "usage: make replay CALL=evals/datasets/calls/<id>"; exit 1; fi
	$(UV) run python -m evals.replay --call $(CALL)

eval:
	$(UV) run python -m evals.run --output-dir evals/reports

load:
	$(UV) run python -m evals.load --concurrency $(N) --output-dir evals/reports

chaos:
	$(UV) run python -m evals.chaos --output-dir evals/reports

# ── Gate tests ──────────────────────────────────────────────────────────────────
# Usage:  make gate M=0
#         make gate M=2    (runs gates 0, 1, 2 cumulatively)
# Output: docs/gates/M<n>.md

gate:
	$(UV) run python scripts/run_gates.py --milestone $(M)

# ── Help ────────────────────────────────────────────────────────────────────────

help:
	@echo ""
	@echo "  make dev            bring up all services (docker compose)"
	@echo "  make dev-down       stop and remove volumes"
	@echo "  make test           all unit tests"
	@echo "  make lint           ruff, pyright, golangci-lint, eslint+tsc"
	@echo "  make contracts      regenerate types from JSON schemas"
	@echo "  make migrate        apply DB migrations"
	@echo "  make replay CALL=…  replay one recorded call"
	@echo "  make eval           full eval suite"
	@echo "  make load N=50      load test with N concurrent calls"
	@echo "  make chaos          chaos test with injected failures"
	@echo "  make gate M=<n>     run cumulative gate tests 0..n"
	@echo ""
