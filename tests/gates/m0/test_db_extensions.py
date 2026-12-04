"""
Gate M0: Postgres is reachable and the vector extension is installed.
"""
import psycopg2
import pytest

from .conftest import POSTGRES_DSN


def test_db_extensions() -> None:
    conn = psycopg2.connect(POSTGRES_DSN, connect_timeout=10)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT extname FROM pg_extension WHERE extname = 'vector'")
            row = cur.fetchone()
            assert row is not None, (
                "pgvector extension not found. Ensure the postgres container uses "
                "pgvector/pgvector:pg16 and the init SQL runs CREATE EXTENSION vector."
            )
            assert row[0] == "vector"

            # Also verify uuid-ossp for UUID generation in migrations
            cur.execute("SELECT extname FROM pg_extension WHERE extname = 'uuid-ossp'")
            row = cur.fetchone()
            assert row is not None, "uuid-ossp extension not found"
    finally:
        conn.close()
