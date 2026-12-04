"""Gate M6: Embeddings job — chunking, storage, tenant isolation."""
from __future__ import annotations

import pytest

from workers.jobs.embeddings import (
    ConstantEmbeddingFn,
    EmbeddingsJob,
    EmbeddingRecord,
    NullEmbeddingStore,
    _chunk_text,
)
from workers.consumer import CallEndedEvent


def _event(transcript_lines: list[str] | None = None, tenant_id: str = "t1") -> CallEndedEvent:
    return CallEndedEvent(
        call_id="c1",
        tenant_id=tenant_id,
        ended_at="2024-01-15T10:00:00Z",
        duration_s=1800,
        transcript_lines=["Hello world."] if transcript_lines is None else transcript_lines,
    )


# ── Chunking ───────────────────────────────────────────────────────────────

def test_chunk_text_single_chunk() -> None:
    text = " ".join(["word"] * 50)  # 50 words < 100 word threshold
    chunks = _chunk_text(text, chunk_words=100, overlap=20)
    assert len(chunks) == 1
    assert chunks[0] == text


def test_chunk_text_exact_size() -> None:
    text = " ".join(["w"] * 100)
    chunks = _chunk_text(text, chunk_words=100, overlap=0)
    assert len(chunks) == 1


def test_chunk_text_multiple_chunks() -> None:
    text = " ".join(["word"] * 250)
    chunks = _chunk_text(text, chunk_words=100, overlap=20)
    assert len(chunks) >= 3


def test_chunk_text_overlap() -> None:
    words = [str(i) for i in range(200)]
    text = " ".join(words)
    chunks = _chunk_text(text, chunk_words=100, overlap=20)
    # Last 20 words of chunk[0] should appear in first 20 words of chunk[1]
    end_of_first = chunks[0].split()[-20:]
    start_of_second = chunks[1].split()[:20]
    assert end_of_first == start_of_second


def test_chunk_empty_text() -> None:
    assert _chunk_text("") == []


def test_chunk_whitespace_only() -> None:
    assert _chunk_text("   ") == []


# ── EmbeddingsJob ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_embeddings_job_stores_chunks() -> None:
    store = NullEmbeddingStore()
    job = EmbeddingsJob(ConstantEmbeddingFn(dims=128), store)
    result = await job.run(_event(["Hello world. " * 20]))
    assert result.success
    assert result.data["chunks_stored"] >= 1
    assert len(store.records) == result.data["chunks_stored"]


@pytest.mark.asyncio
async def test_embeddings_job_records_have_correct_tenant() -> None:
    store = NullEmbeddingStore()
    job = EmbeddingsJob(ConstantEmbeddingFn(dims=4), store)
    await job.run(_event(tenant_id="tenant-99"))
    for record in store.records:
        assert record.tenant_id == "tenant-99"


@pytest.mark.asyncio
async def test_embeddings_job_records_have_correct_call_id() -> None:
    store = NullEmbeddingStore()
    job = EmbeddingsJob(ConstantEmbeddingFn(dims=4), store)
    event = _event()
    event_with_call = CallEndedEvent(
        call_id="call-XYZ", tenant_id="t1",
        ended_at="2024-01-15T10:00:00Z", duration_s=100,
        transcript_lines=["Some text here."],
    )
    await job.run(event_with_call)
    for record in store.records:
        assert record.call_id == "call-XYZ"


@pytest.mark.asyncio
async def test_embeddings_job_chunk_indices_sequential() -> None:
    store = NullEmbeddingStore()
    job = EmbeddingsJob(ConstantEmbeddingFn(dims=4), store)
    # 300 words → multiple chunks
    transcript = " ".join(["word"] * 300)
    await job.run(_event([transcript]))
    indices = [r.chunk_index for r in store.records]
    assert indices == list(range(len(store.records)))


@pytest.mark.asyncio
async def test_embeddings_job_embedding_dimensions_correct() -> None:
    store = NullEmbeddingStore()
    dims = 256
    job = EmbeddingsJob(ConstantEmbeddingFn(dims=dims), store)
    await job.run(_event(["Some text."]))
    for record in store.records:
        assert len(record.embedding) == dims


@pytest.mark.asyncio
async def test_embeddings_job_empty_transcript() -> None:
    store = NullEmbeddingStore()
    job = EmbeddingsJob(ConstantEmbeddingFn(), store)
    result = await job.run(_event([]))
    assert result.success
    assert result.data["chunks_stored"] == 0
    assert len(store.records) == 0


@pytest.mark.asyncio
async def test_embeddings_job_store_failure_returns_error_result() -> None:
    class BrokenStore:
        async def upsert(self, record: EmbeddingRecord) -> None:
            raise RuntimeError("pgvector unavailable")

    job = EmbeddingsJob(ConstantEmbeddingFn(), BrokenStore())
    result = await job.run(_event(["Some text."]))
    assert not result.success
    assert result.error is not None
