from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable

from osint_feed_sdk import Feed, HttpClient
from osint_shared.events import NormalizedEvent


class Feed(Feed):  # type: ignore[misc, valid-type]
    """Streaming AIS feed (aisstream.io websocket). The worker runs bounded
    streaming sessions; this class only parses messages so it stays testable."""

    def fetch(self, client: HttpClient) -> Any:  # pragma: no cover - streaming feeds don't poll
        raise NotImplementedError("aisstream_vessels is a streaming feed; use the worker stream task")

    def parse_message(self, msg: dict[str, Any]) -> Iterable[NormalizedEvent]:
        message = msg.get("Message") or {}
        if message.get("MessageType") != "PositionReport":
            return
        report = message.get("PositionReport") or {}
        meta = msg.get("MetaData") or {}
        lat, lon = report.get("Latitude"), report.get("Longitude")
        mmsi = meta.get("MMSI") or report.get("UserID")
        if lat is None or lon is None or mmsi is None:
            return
        time_utc = meta.get("time_utc")
        try:
            observed = datetime.fromisoformat(str(time_utc).replace("Z", "+00:00")) if time_utc else datetime.now(timezone.utc)
        except ValueError:
            observed = datetime.now(timezone.utc)
        yield NormalizedEvent(
            source=self.config.name,
            type=self.config.type,
            observed_at=observed,
            geometry={"type": "Point", "coordinates": [float(lon), float(lat)]},
            title=f"Vessel MMSI {mmsi}",
            description=f"speed {report.get('Sog')} kn, course {report.get('Cog')}",
            properties={
                "mmsi": mmsi,
                "name": meta.get("ShipName"),
                "sog_knots": report.get("Sog"),
                "cog": report.get("Cog"),
                "nav_status": report.get("NavigationalStatus"),
            },
            external_id=f"{mmsi}",
            confidence=0.85,
            raw_ref="https://aisstream.io",
            license=self.config.license,
            entity_kind="vessel",
            entity_key=str(mmsi),
        )

    def parse(self, raw: Any) -> Iterable[NormalizedEvent]:
        return self.parse_message(raw)
