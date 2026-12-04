"""M0 gate test fixtures and configuration."""
import os
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[3]

# Service endpoints — read from env with docker-compose defaults
POSTGRES_DSN = os.getenv("POSTGRES_DSN", "postgresql://tellr:tellr@localhost:5433/tellr")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
NATS_URL = os.getenv("NATS_URL", "nats://localhost:4222")
S3_ENDPOINT = os.getenv("S3_ENDPOINT", "http://localhost:9000")
S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY_ID", "test")
S3_SECRET_KEY = os.getenv("S3_SECRET_ACCESS_KEY", "test")
S3_BUCKET = os.getenv("S3_BUCKET", "tellr-audio")
TEMPO_URL = os.getenv("TEMPO_URL", "http://localhost:3200")
OTEL_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
GRAFANA_URL = os.getenv("GRAFANA_URL", "http://localhost:3000")
PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://localhost:9090")
LANGFUSE_URL = os.getenv("LANGFUSE_URL", "http://localhost:3001")
NATS_MONITOR_URL = os.getenv("NATS_MONITOR_URL", "http://localhost:8222")
MINIO_API_URL = os.getenv("MINIO_API_URL", "http://localhost:9000")
OTEL_HEALTH_URL = os.getenv("OTEL_HEALTH_URL", "http://localhost:13133")
