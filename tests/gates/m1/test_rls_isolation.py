"""
Gate M1: Row-Level Security prevents cross-tenant data access.

We create two tenants and two memberships in separate transactions
(setting app.tenant_id each time), then verify that querying memberships
with one tenant's context returns zero rows from the other tenant.
"""
import uuid

import psycopg2
import pytest

from tests.gates.m0.conftest import POSTGRES_DSN


def _conn():
    return psycopg2.connect(POSTGRES_DSN, connect_timeout=10)


def _make_tenant(cur, name: str) -> str:
    slug = name.lower().replace(" ", "-") + "-" + uuid.uuid4().hex[:6]
    cur.execute(
        "INSERT INTO tenants (name, slug) VALUES (%s, %s) RETURNING id",
        (name, slug),
    )
    return str(cur.fetchone()[0])


def _make_user(cur) -> str:
    email = f"gate-m1-{uuid.uuid4().hex[:8]}@example.com"
    cur.execute(
        "INSERT INTO users (email) VALUES (%s) RETURNING id",
        (email,),
    )
    return str(cur.fetchone()[0])


def test_rls_isolation() -> None:
    conn_a = _conn()
    conn_b = _conn()
    try:
        # --- Setup: create two tenants + one member each (bypassing RLS as superuser) ---
        with conn_a.cursor() as cur:
            tid_a = _make_tenant(cur, "Tenant Alpha")
            tid_b = _make_tenant(cur, "Tenant Beta")
            uid_a = _make_user(cur)
            uid_b = _make_user(cur)
            cur.execute(
                "INSERT INTO memberships (tenant_id, user_id, role) VALUES (%s, %s, 'rep')",
                (tid_a, uid_a),
            )
            cur.execute(
                "INSERT INTO memberships (tenant_id, user_id, role) VALUES (%s, %s, 'rep')",
                (tid_b, uid_b),
            )
        conn_a.commit()

        # --- Test: query as the non-superuser app role with tenant A's context ---
        # RLS only enforces for non-superusers; SET ROLE switches to tellr_app.
        with conn_b.cursor() as cur:
            cur.execute("BEGIN")
            cur.execute("SET ROLE tellr_app")
            cur.execute("SELECT set_config('app.tenant_id', %s, true)", (tid_a,))
            cur.execute("SELECT tenant_id FROM memberships")
            rows = cur.fetchall()
            tenant_ids_seen = {str(r[0]) for r in rows}
            assert tid_b not in tenant_ids_seen, (
                f"RLS FAILURE: tenant A's context can see tenant B's membership row. "
                f"Seen tenant IDs: {tenant_ids_seen}"
            )
            assert tid_a in tenant_ids_seen, (
                f"Expected to see tenant A's own membership, got: {tenant_ids_seen}"
            )
            cur.execute("RESET ROLE")
        conn_b.rollback()

    finally:
        # Cleanup: remove test data
        with conn_a.cursor() as cur:
            cur.execute("DELETE FROM memberships WHERE tenant_id IN (%s, %s)", (tid_a, tid_b))
            cur.execute("DELETE FROM users WHERE id IN (%s, %s)", (uid_a, uid_b))
            cur.execute("DELETE FROM tenants WHERE id IN (%s, %s)", (tid_a, tid_b))
        conn_a.commit()
        conn_a.close()
        conn_b.close()
