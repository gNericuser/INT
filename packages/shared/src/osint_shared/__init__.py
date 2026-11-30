"""Shared primitives for the OSINT fusion platform."""

from .config import Settings, get_settings
from .events import NormalizedEvent

__all__ = ["Settings", "get_settings", "NormalizedEvent"]
