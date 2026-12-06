"""Playbook embedder job — chunks uploaded playbook text and stores vectors in playbook_chunks.

Triggered by NATS `playbooks.updated` message:
  {"playbook_id": "...", "tenant_id": "...", "content": "..."}

Chunking strategy — markdown-aware two-pass:
  Pass 1: split on ## / ### headers so each section is a logical unit.
  Pass 2: any section longer than _CHUNK_WORDS is split into overlapping
          word-window sub-chunks, each prefixed with its header so the LLM
          always knows which section a chunk came from.

  Plain text (no headers) falls back to the original sliding-window approach.

Embedding: uses OpenAI text-embedding-3-small when OPENAI_API_KEY is set.
Fallback: stores chunks with null embedding so the rows exist for future
          full-text search (Postgres tsvector).
"""
from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass

import psycopg2

log = logging.getLogger(__name__)

_CHUNK_WORDS = 150   # max words per chunk sent to the LLM / embedding model
_CHUNK_OVERLAP = 30  # words re-used between adjacent sub-chunks of the same section


def _split_words(text: str, max_words: int, overlap: int) -> list[str]:
    """Plain sliding-window word chunker — used as a fallback for oversized sections."""
    words = text.split()
    if not words:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(words):
        end = min(start + max_words, len(words))
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start += max_words - overlap
    return chunks


def chunk_markdown(
    text: str,
    max_words: int = _CHUNK_WORDS,
    overlap: int = _CHUNK_OVERLAP,
) -> list[str]:
    """Markdown-aware chunker.

    1. Split the document on lines that begin a ## or ### heading.
       Each section (heading + its body) becomes one logical unit.
    2. If a section fits within max_words → one chunk, kept intact.
    3. If a section is too long → split its body into overlapping sub-chunks;
       every sub-chunk is prefixed with the section heading so context is
       never lost when the chunk is retrieved in isolation.
    4. If the document has no markdown headings at all → fall back to plain
       sliding-window chunking so plain-text playbooks still work.

    Example (max_words=10, overlap=3):

      Input section (12 words):
        ## Pricing Objection
        Never quote a number. Ask what they spend today. Then anchor on ROI.

      Sub-chunk 0:
        ## Pricing Objection
        Never quote a number. Ask what they spend today.

      Sub-chunk 1  (overlap re-uses "Ask what they"):
        ## Pricing Objection
        Ask what they spend today. Then anchor on ROI.
    """
    # Split on lines that start a ## or ### heading (keep the heading in its section).
    sections = re.split(r"\n(?=#{2,3} )", text.strip())

    # If no markdown headings found, fall back to plain word chunking.
    if len(sections) <= 1 and not re.match(r"#{2,3} ", text.strip()):
        return _split_words(text, max_words, overlap)

    chunks: list[str] = []
    for section in sections:
        section = section.strip()
        if not section:
            continue

        words = section.split()
        if len(words) <= max_words:
            # Whole section fits — keep it as one chunk.
            chunks.append(section)
        else:
            # Section is too long — split the body into overlapping sub-chunks
            # and prefix each with the heading line for context.
            lines = section.split("\n", 1)
            heading = lines[0].strip()          # e.g. "## Pricing Objection"
            body = lines[1].strip() if len(lines) > 1 else ""
            body_words = body.split()

            start = 0
            while start < len(body_words):
                end = min(start + max_words, len(body_words))
                sub_chunk = heading + "\n" + " ".join(body_words[start:end])
                chunks.append(sub_chunk)
                if end == len(body_words):
                    break
                start += max_words - overlap

    return chunks


@dataclass
class PlaybookUpdatedEvent:
    playbook_id: str
    tenant_id: str
    content: str


async def run_playbook_embed(event: PlaybookUpdatedEvent) -> None:
    """Chunk content, optionally embed, upsert into playbook_chunks."""
    chunks = chunk_markdown(event.content)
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
