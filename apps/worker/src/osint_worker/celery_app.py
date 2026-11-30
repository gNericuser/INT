"""Celery application. The beat schedule is built dynamically from the feed
registry, so adding feeds/<name>/feed.yaml automatically schedules ingestion."""

from __future__ import annotations

import asyncio
import json
import os
import time
from datetime import timedelta

from celery import Celery
from osint_feed_sdk import registry
from osint_shared.config import get_settings
from osint_shared.db import Base, create_engine_for, session_factory_for
import osint_shared.models  # noqa: F401  (registers tables on Base.metadata)

settings = get_settings()

celery = Celery("osint_worker", broker=settings.REDIS_URL, backend=settings.REDIS_URL)
celery.conf.timezone = "UTC"
celery.conf.task_serializer = "json"
celery.conf.result_serializer = "json"

engine = create_engine_for(settings.DATABASE_URL)
factory = session_factory_for(engine)
if settings.AUTO_CREATE_DB:
    Base.metadata.create_all(engine)


@celery.task(name="osint.ingest_feed")
def ingest_feed(name: str) -> dict:
    from osint_pipeline import ingest_feed_by_name

    return ingest_feed_by_name(name, factory, settings)


@celery.task(name="osint.stream_feed")
def stream_feed(name: str) -> dict:
    """Run one bounded streaming session (e.g. AIS websocket), then let beat re-enqueue."""
    config, feed = registry.load(name)
    if not config.stream:
        return {"source": name, "status": "not-a-stream-feed"}
    return asyncio.run(_stream_session(config, feed))


async def _stream_session(config, feed) -> dict:
    api_key = os.environ.get("AISSTREAM_API_KEY", "")
    if not api_key:
        return {"source": config.name, "status": "disabled", "reason": "AISSTREAM_API_KEY not set"}
    import websockets
    from osint_pipeline import process_events

    buffer: list = []
    stored = 0
    uri = "wss://stream.aisstream.io/v0/stream"
    subscribe_msg = json.dumps(
        {
            "APIKey": api_key,
            "BoundingBoxes": [[-90.0, -180.0], [90.0, 180.0]],
            "FilterMessageTypes": ["PositionReport"],
        }
    )
    deadline = time.monotonic() + config.stream_seconds
    try:
        async with websockets.connect(uri, max_size=10 * 1024 * 1024) as ws:
            await ws.send(subscribe_msg)
            while time.monotonic() < deadline:
                remaining = deadline - time.monotonic()
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=max(remaining, 0.1))
                except asyncio.TimeoutError:
                    break
                buffer.extend(feed.parse_message(json.loads(msg)))
                if len(buffer) >= 500:
                    stats = process_events(buffer, factory, settings)
                    stored += stats.stored
                    buffer = []
    except Exception as exc:
        return {"source": config.name, "status": "error", "error": str(exc), "stored": stored}
    if buffer:
        stats = process_events(buffer, factory, settings)
        stored += stats.stored
    return {"source": config.name, "status": "ok", "stored": stored}


@celery.task(name="osint.cleanup")
def cleanup() -> dict:
    from osint_pipeline.ingest import cleanup_retention

    return cleanup_retention(factory, settings.RETENTION_DAYS)


beat_schedule: dict = {}
for _cfg in registry.discover():
    if not _cfg.enabled:
        continue
    if _cfg.stream:
        beat_schedule[f"stream-{_cfg.name}"] = {
            "task": "osint.stream_feed",
            "schedule": timedelta(seconds=_cfg.stream_seconds),
            "args": (_cfg.name,),
        }
    else:
        beat_schedule[f"ingest-{_cfg.name}"] = {
            "task": "osint.ingest_feed",
            "schedule": timedelta(seconds=_cfg.schedule_seconds),
            "args": (_cfg.name,),
        }
beat_schedule["cleanup-retention"] = {"task": "osint.cleanup", "schedule": timedelta(hours=1)}
celery.conf.beat_schedule = beat_schedule
