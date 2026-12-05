"""Workers service entry point — subscribes to NATS calls.ended and runs post-call jobs."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import signal

log = logging.getLogger(__name__)


async def run() -> None:
    import nats

    from workers.consumer import CallEndedEvent, WorkerConsumer
    from workers.jobs.embeddings import ConstantEmbeddingFn, EmbeddingsJob, NullEmbeddingStore
    from workers.jobs.scorecard import ScorecardJob
    from workers.jobs.summary import ScriptedSummaryLLM, SummaryJob

    nats_url = os.environ.get("NATS_URL", "nats://localhost:4222")
    nc = await nats.connect(nats_url)
    log.info("workers connected to NATS", extra={"url": nats_url})

    # Build jobs — use scripted stubs if no API keys set
    anthropic_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if anthropic_key:
        from workers.jobs.summary import AnthropicSummaryLLM
        summary_llm = AnthropicSummaryLLM(
            api_key=anthropic_key,
            model=os.environ.get("COACH_MODEL", "claude-sonnet-4-6"),
            fallback_model=os.environ.get("COACH_FALLBACK_MODEL", "claude-haiku-4-5-20251001"),
        )
    else:
        summary_llm = ScriptedSummaryLLM([])

    consumer = WorkerConsumer(jobs=[
        ScorecardJob(),
        SummaryJob(llm=summary_llm),
        EmbeddingsJob(embed_fn=ConstantEmbeddingFn(), store=NullEmbeddingStore()),
    ])

    async def message_handler(msg: nats.aio.msg.Msg) -> None:
        try:
            event_data = json.loads(msg.data.decode())
            event = CallEndedEvent(
                call_id=event_data["call_id"],
                tenant_id=event_data["tenant_id"],
                ended_at=event_data.get("ended_at", ""),
                duration_s=event_data.get("duration_s", 0.0),
                transcript_lines=event_data.get("transcript_lines", []),
                utterances_for_score=event_data.get("utterances_for_score", []),
            )
            result = await consumer.handle(event)
            log.info(
                "post-call jobs done",
                extra={
                    "call_id": result.call_id,
                    "all_ok": result.all_successful,
                    "failed": result.failed_jobs,
                },
            )
        except Exception:
            log.exception("worker message handler error")

    sub = await nc.subscribe("calls.ended", cb=message_handler)
    log.info("subscribed to calls.ended")

    async def playbook_handler(msg: nats.aio.msg.Msg) -> None:
        try:
            from workers.jobs.playbook_embedder import PlaybookUpdatedEvent, run_playbook_embed
            data = json.loads(msg.data.decode())
            event = PlaybookUpdatedEvent(
                playbook_id=data["playbook_id"],
                tenant_id=data["tenant_id"],
                content=data["content"],
            )
            await run_playbook_embed(event)
        except Exception:
            log.exception("playbook_handler error")

    playbook_sub = await nc.subscribe("playbooks.updated", cb=playbook_handler)
    log.info("subscribed to playbooks.updated")

    stop = asyncio.Event()

    def _signal_handler() -> None:
        log.info("shutdown signal received")
        stop.set()

    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGINT, _signal_handler)
    loop.add_signal_handler(signal.SIGTERM, _signal_handler)

    await stop.wait()
    await sub.unsubscribe()
    await playbook_sub.unsubscribe()
    await nc.drain()
    log.info("workers shutdown complete")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    asyncio.run(run())


if __name__ == "__main__":
    main()
