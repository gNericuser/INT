"""Event bus abstraction.

- memory mode: in-process asyncio pub/sub (tests, single-process dev)
- redis mode: worker publishes via redis-py (sync), API subscribes via redis.asyncio
"""

from __future__ import annotations

import asyncio
from typing import AsyncIterator


class MemoryBus:
    def __init__(self) -> None:
        self._subs: dict[str, list[asyncio.Queue[str]]] = {}

    def publish(self, channel: str, message: str) -> None:
        for q in list(self._subs.get(channel, [])):
            q.put_nowait(message)

    async def subscribe(self, channel: str) -> AsyncIterator[str]:
        q: asyncio.Queue[str] = asyncio.Queue()
        self._subs.setdefault(channel, []).append(q)
        try:
            while True:
                yield await q.get()
        finally:
            if q in self._subs.get(channel, []):
                self._subs[channel].remove(q)


_MEMORY_BUS = MemoryBus()


def memory_bus() -> MemoryBus:
    return _MEMORY_BUS


def publish(redis_url: str | None, channel: str, message: str) -> None:
    """Publish from any process. With redis_url=None this is an in-process publish."""
    if not redis_url:
        _MEMORY_BUS.publish(channel, message)
        return
    import redis

    redis.Redis.from_url(redis_url).publish(channel, message)


async def subscribe(redis_url: str | None, channel: str) -> AsyncIterator[str]:
    if not redis_url:
        async for msg in _MEMORY_BUS.subscribe(channel):
            yield msg
        return
    import redis.asyncio as aioredis

    client = aioredis.from_url(redis_url)
    pubsub = client.pubsub()
    await pubsub.subscribe(channel)
    try:
        async for msg in pubsub.listen():
            if msg.get("type") == "message":
                data = msg["data"]
                yield data.decode("utf-8") if isinstance(data, bytes) else str(data)
    finally:
        await pubsub.unsubscribe(channel)
        await client.aclose()
