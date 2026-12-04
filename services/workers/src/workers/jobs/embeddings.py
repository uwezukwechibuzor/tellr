"""Embeddings job — chunks the call transcript and stores vectors in pgvector.

Uses Anthropic (or OpenAI) embedding API to generate a vector per chunk,
then UPSERTs into the `playbook_chunks` table (pgvector).

For tests, the EmbeddingStore and EmbeddingFn are Protocol-based so the
job runs without a real database or embedding API.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from workers.jobs.base import JobResult

log = logging.getLogger(__name__)

_CHUNK_WORDS = 100  # target words per chunk
_CHUNK_OVERLAP = 20  # overlap in words between adjacent chunks


def _chunk_text(text: str, chunk_words: int = _CHUNK_WORDS, overlap: int = _CHUNK_OVERLAP) -> list[str]:
    """Split text into overlapping word-window chunks."""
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


@dataclass(frozen=True)
class EmbeddingRecord:
    chunk_text: str
    embedding: list[float]
    call_id: str
    tenant_id: str
    chunk_index: int


@runtime_checkable
class EmbeddingFn(Protocol):
    """Generates a float vector for a text string."""

    async def embed(self, text: str) -> list[float]:
        ...


@runtime_checkable
class EmbeddingStore(Protocol):
    """Persists embedding records (wraps pgvector INSERT/UPSERT)."""

    async def upsert(self, record: EmbeddingRecord) -> None:
        ...


class NullEmbeddingStore:
    """No-op store for tests."""

    def __init__(self) -> None:
        self.records: list[EmbeddingRecord] = []

    async def upsert(self, record: EmbeddingRecord) -> None:
        self.records.append(record)


class ConstantEmbeddingFn:
    """Returns a fixed-length zero vector — for tests only."""

    def __init__(self, dims: int = 1536) -> None:
        self._dims = dims

    async def embed(self, text: str) -> list[float]:  # noqa: ARG002
        return [0.0] * self._dims


class EmbeddingsJob:
    """Post-call embeddings job: chunks transcript → embed → store."""

    name = "embeddings"

    def __init__(self, embed_fn: EmbeddingFn, store: EmbeddingStore) -> None:
        self._embed_fn = embed_fn
        self._store = store

    async def run(self, event: Any) -> JobResult:
        call_id: str = getattr(event, "call_id", "")
        tenant_id: str = getattr(event, "tenant_id", "")
        transcript_lines: list[str] = getattr(event, "transcript_lines", [])

        full_text = " ".join(transcript_lines)
        chunks = _chunk_text(full_text)

        try:
            stored = 0
            for idx, chunk in enumerate(chunks):
                vec = await self._embed_fn.embed(chunk)
                record = EmbeddingRecord(
                    chunk_text=chunk,
                    embedding=vec,
                    call_id=call_id,
                    tenant_id=tenant_id,
                    chunk_index=idx,
                )
                await self._store.upsert(record)
                stored += 1
            return JobResult(
                job_name=self.name,
                success=True,
                data={"chunks_stored": stored, "call_id": call_id},
            )
        except Exception as exc:  # noqa: BLE001
            log.exception("embeddings job failed for call %s", call_id)
            return JobResult(job_name=self.name, success=False, data={}, error=str(exc))
