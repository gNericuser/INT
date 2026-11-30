from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable

from osint_feed_sdk import Feed, HttpClient
from osint_shared.events import NormalizedEvent


class Feed(Feed):  # type: ignore[misc, valid-type]
    def fetch(self, client: HttpClient) -> Any:
        return client.get(self.config.url, rps=self.config.rate_limit_rps, respect_robots=self.config.respect_robots).json()

    def parse(self, raw: Any) -> Iterable[NormalizedEvent]:
        for feat in raw.get("features", []):
            props = feat.get("properties", {})
            geom = feat.get("geometry") or {}
            coords = geom.get("coordinates")
            if not coords or len(coords) < 2:
                continue
            lon, lat = float(coords[0]), float(coords[1])
            depth = float(coords[2]) if len(coords) > 2 and coords[2] is not None else None
            mag = props.get("mag")
            place = props.get("place") or "Unknown location"
            ts = props.get("time")
            observed = datetime.fromtimestamp(ts / 1000.0, tz=timezone.utc) if ts else datetime.now(timezone.utc)
            mag_str = f"{mag:.1f}" if isinstance(mag, (int, float)) else "?"
            yield NormalizedEvent(
                source=self.config.name,
                type=self.config.type,
                observed_at=observed,
                geometry={"type": "Point", "coordinates": [lon, lat]},
                title=f"M{mag_str} earthquake — {place}",
                description=props.get("title"),
                properties={
                    "mag": mag,
                    "depth_km": depth,
                    "place": place,
                    "tsunami": bool(props.get("tsunami")),
                    "url": props.get("url"),
                },
                external_id=feat.get("id"),
                confidence=0.95,
                raw_ref=props.get("url"),
                license=self.config.license,
            )
