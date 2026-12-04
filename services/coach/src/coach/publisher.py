"""Publisher abstractions — deliver tips to Redis pub/sub.

Redis channel: t:{tenant_id}:call:{call_id}:tips
"""
from __future__ import annotations

import json
import logging
from dataclasses import asdict
from typing import Protocol, runtime_checkable

log = logging.getLogger(__name__)


@runtime_checkable
class Publisher(Protocol):
    async def publish(
        self,
        tenant_id: str,
        call_id: str,
        tip_payload: dict,  # type: ignore[type-arg]
    ) -> None: ...

    async def close(self) -> None: ...


class NullPublisher:
    """No-op publisher — used in tests and when Redis is unavailable.

    Records all published payloads in `self.messages` for test assertions.
    """

    def __init__(self) -> None:
        self.messages: list[dict] = []  # type: ignore[type-arg]

    async def publish(self, tenant_id: str, call_id: str, tip_payload: dict) -> None:  # type: ignore[type-arg]
        log.debug("NullPublisher: %s", tip_payload.get("tip", ""))
        self.messages.append(tip_payload)

    async def close(self) -> None:
        pass


class RedisPublisher:
    """Publishes tips to Redis pub/sub on t:{tenant_id}:call:{call_id}:tips.

    Uses a XADD to the Redis stream so the gateway can replay buffered tips
    to reconnecting clients (60 s buffer per AGENTS.md §8).
    """

    def __init__(self, redis_url: str = "redis://localhost:6379/0") -> None:
        self._redis_url = redis_url
        self._client: object | None = None

    async def _get_client(self) -> object:
        if self._client is None:
            import redis.asyncio as aioredis  # type: ignore[import]
            self._client = aioredis.from_url(self._redis_url)
        return self._client

    async def publish(self, tenant_id: str, call_id: str, tip_payload: dict) -> None:  # type: ignore[type-arg]
        channel = f"t:{tenant_id}:call:{call_id}:tips"
        client = await self._get_client()
        msg_id = await client.xadd(channel, {"data": json.dumps(tip_payload)}, maxlen=100)  # type: ignore[attr-defined]
        log.info("tip published to Redis channel=%s msg_id=%s tip=%r", channel, msg_id, tip_payload.get("tip", "")[:60])

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()  # type: ignore[attr-defined]
            self._client = None
