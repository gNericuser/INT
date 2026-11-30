from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


class FeedConfig(BaseModel):
    """Declarative per-feed configuration, loaded from feeds/<name>/feed.yaml.

    A feed can be added without touching core code: drop a directory with a
    feed.yaml (metadata, schedule, rate limit, source URL) and a feed.py that
    implements the Feed interface.
    """

    name: str
    type: str  # normalized event type produced by this feed
    enabled: bool = True
    schedule_seconds: int = 300
    url: str | None = None  # poll endpoint; None for file/stream feeds
    params: dict[str, Any] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)
    auth_env: str | None = None  # name of an env var holding a bearer token
    rate_limit_rps: float = 0.5  # max requests per second to this host
    respect_robots: bool = True
    license: str | None = None  # license/attribution of the source data
    stream: bool = False  # streaming feed (e.g. websocket) handled by the worker
    stream_seconds: int = 300  # how long one stream session runs before reconnecting
    options: dict[str, Any] = Field(default_factory=dict)  # feed-specific settings

    @classmethod
    def from_yaml(cls, path: Path) -> "FeedConfig":
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        data.setdefault("name", path.parent.name)
        return cls(**data)
