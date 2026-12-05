"""Playbook embedder job — chunks uploaded playbook text and stores vectors in playbook_chunks.

Triggered by NATS `playbooks.updated` message:
  {"playbook_id": "...", "tenant_id": "...", "content": "..."}

Embedding: uses OpenAI text-embedding-3-small when OPENAI_API_KEY is set.
Fallback: stores chunks with null embedding so the rows exist for future text search.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass

import psycopg2

log = logging.getLogger(__name__)

_CHUNK_WORDS = 150
_CHUNK_OVERLAP = 30


def _chunk_text(text: str, chunk_words: int = _CHUNK_WORDS, overlap: int = _CHUNK_OVERLAP) -> list[str]:
    words = text.split()
    if not words:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(words):
        end = min(start + chunk_words, len(words))
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start += chunk_words - overlap
    return chunks


@dataclass
class PlaybookUpdatedEvent:
    playbook_id: str
    tenant_id: str
    content: str


async def run_playbook_embed(event: PlaybookUpdatedEvent) -> None:
    """Chunk content, optionally embed, upsert into playbook_chunks."""
    chunks = _chunk_text(event.content)
    if not chunks:
        log.warning("playbook %s has no content to embed", event.playbook_id)
        return

    embeddings = await _get_embeddings(chunks)

    dsn = os.environ.get("POSTGRES_DSN", "postgresql://tellr:tellr@localhost:5433/tellr")
    conn = psycopg2.connect(dsn)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT set_config('app.tenant_id', %s, true)", (event.tenant_id,))
            cur.execute(
                "DELETE FROM playbook_chunks WHERE playbook_id = %s::uuid AND tenant_id = %s::uuid",
                (event.playbook_id, event.tenant_id),
            )
            for idx, (chunk, emb) in enumerate(zip(chunks, embeddings)):
                emb_literal = (
                    "[" + ",".join(str(v) for v in emb) + "]" if emb is not None else None
                )
                cur.execute(
                    """INSERT INTO playbook_chunks
                           (tenant_id, playbook_id, chunk_index, content, embedding)
                       VALUES (%s::uuid, %s::uuid, %s, %s, %s::vector)""",
                    (event.tenant_id, event.playbook_id, idx, chunk, emb_literal),
                )
        conn.commit()
        log.info(
            "playbook embedded",
            extra={
                "playbook_id": event.playbook_id,
                "chunks": len(chunks),
                "has_vectors": embeddings[0] is not None,
            },
        )
    except Exception:
        conn.rollback()
        log.exception("playbook_embedder: db write failed for %s", event.playbook_id)
    finally:
        conn.close()


async def _get_embeddings(texts: list[str]) -> list[list[float] | None]:
    openai_key = os.environ.get("OPENAI_API_KEY", "")
    if not openai_key:
        log.info("OPENAI_API_KEY not set — storing playbook chunks without vectors")
        return [None] * len(texts)
    try:
        from openai import AsyncOpenAI  # type: ignore[import]
        client = AsyncOpenAI(api_key=openai_key)
        response = await client.embeddings.create(
            model="text-embedding-3-small",
            input=texts,
        )
        return [item.embedding for item in response.data]
    except Exception:
        log.exception("embedding API call failed — storing chunks without vectors")
        return [None] * len(texts)
