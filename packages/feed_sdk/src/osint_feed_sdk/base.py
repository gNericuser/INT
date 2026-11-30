from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any, Iterable

from osint_shared.events import NormalizedEvent

from .config import FeedConfig

if TYPE_CHECKING:
    from .http import HttpClient


class Feed(ABC):
    """Base class for every data feed.

    Subclasses implement fetch() (get raw data) and parse() (raw -> NormalizedEvent).
    The default run() wires them together; streaming feeds override run_stream()
    or are handled specially by the worker.
    """

    def __init__(self, config: FeedConfig) -> None:
        self.config = config

    @abstractmethod
    def fetch(self, client: "HttpClient") -> Any:
        """Fetch raw data from the source. `client` is rate-limited and robots-aware."""

    @abstractmethod
    def parse(self, raw: Any) -> Iterable[NormalizedEvent]:
        """Normalize raw data into zero or more NormalizedEvents."""

    def run(self, client: "HttpClient") -> list[NormalizedEvent]:
        return list(self.parse(self.fetch(client)))

    def provenance(self) -> dict[str, str | None]:
        return {"source": self.config.name, "license": self.config.license}
