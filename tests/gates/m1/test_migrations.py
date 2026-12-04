"""
Gate M1: DB migrations created all required tables with RLS enabled.
Requires Postgres to be running (from make dev).
"""
import psycopg2
import pytest

from tests.gates.m0.conftest import POSTGRES_DSN

REQUIRED_TABLES = {
    "tenants",
    "users",
    "memberships",
    "integrations",
    "playbooks",
    "playbook_chunks",
    "calls",
    "participants",
    "utterances",
    "triggers",
    "tips",
    "tip_feedback",
    "call_summaries",
    "audit_log",
}

RLS_TABLES = REQUIRED_TABLES - {"tenants", "users"}


def test_all_tables_exist() -> None:
    conn = psycopg2.connect(POSTGRES_DSN, connect_timeout=10)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
            )
            existing = {row[0] for row in cur.fetchall()}
        missing = REQUIRED_TABLES - existing
        assert not missing, f"Missing tables: {missing}"
    finally:
        conn.close()


def test_rls_enabled_on_tenant_tables() -> None:
    conn = psycopg2.connect(POSTGRES_DSN, connect_timeout=10)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND rowsecurity = true"
            )
            rls_tables = {row[0] for row in cur.fetchall()}
        missing_rls = RLS_TABLES - rls_tables
        assert not missing_rls, (
            f"RLS not enabled on: {missing_rls}. "
            "Every tenant table must have ALTER TABLE ... ENABLE ROW LEVEL SECURITY."
        )
    finally:
        conn.close()


def test_migrations_idempotent() -> None:
    """Running migrate a second time must not fail (ErrNoChange is handled)."""
    import subprocess
    from pathlib import Path
    repo_root = Path(__file__).parents[3]
    result = subprocess.run(
        ["go", "run", ".", "-migrate"],
        cwd=str(repo_root / "services" / "api"),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, (
        f"Second migrate run failed:\n{result.stdout}\n{result.stderr}"
    )
