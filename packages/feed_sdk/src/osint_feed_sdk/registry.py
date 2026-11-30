"""Discovers and loads feed plugins from the feeds directory.

Layout per feed:
    feeds/<name>/feed.yaml   -> FeedConfig
    feeds/<name>/feed.py     -> module defining `class Feed(FeedBase)`
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

from .base import Feed
from .config import FeedConfig

CONFIG_FILENAME = "feed.yaml"
MODULE_FILENAME = "feed.py"


def feeds_dir() -> Path:
    raw = os.environ.get("OSINT_FEEDS_DIR") or "feeds"
    return Path(raw).resolve()


def discover() -> list[FeedConfig]:
    root = feeds_dir()
    configs: list[FeedConfig] = []
    if not root.is_dir():
        return configs
    for child in sorted(root.iterdir()):
        cfg_path = child / CONFIG_FILENAME
        if child.is_dir() and cfg_path.is_file():
            configs.append(FeedConfig.from_yaml(cfg_path))
    return configs


def load(name: str) -> tuple[FeedConfig, Feed]:
    root = feeds_dir()
    cfg_path = root / name / CONFIG_FILENAME
    module_path = root / name / MODULE_FILENAME
    if not cfg_path.is_file() or not module_path.is_file():
        raise FileNotFoundError(f"feed {name!r} not found under {root} (needs {CONFIG_FILENAME} and {MODULE_FILENAME})")
    config = FeedConfig.from_yaml(cfg_path)
    spec = importlib.util.spec_from_file_location(f"osint_feed_{name}", module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load feed module {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    feed_cls = getattr(module, "Feed", None)
    if feed_cls is None or not (isinstance(feed_cls, type) and issubclass(feed_cls, Feed)):
        raise ImportError(f"feed {name!r} must define a class named Feed subclassing osint_feed_sdk.Feed")
    return config, feed_cls(config)


def load_all() -> dict[str, tuple[FeedConfig, Feed]]:
    return {cfg.name: load(cfg.name) for cfg in discover()}
