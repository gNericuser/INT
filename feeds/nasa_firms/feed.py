from __future__ import annotations

import csv
import io
import os
from datetime import datetime, timezone
from typing import Any, Iterable

from osint_feed_sdk import Feed, HttpClient
from osint_shared.events import NormalizedEvent

BASE_URL = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"


class Feed(Feed):  # type: ignore[misc, valid-type]
    def _map_key(self) -> str | None:
        env_name = self.config.options.get("map_key_env", "FIRMS_MAP_KEY")
        return os.environ.get(env_name) or None

    def fetch(self, client: HttpClient) -> Any:
        key = self._map_key()
        if not key:
            raise RuntimeError("FIRMS_MAP_KEY is not set; feed stays disabled")
        product = self.config.options.get("product", "VIIRS_SNPP_NRT")
        area = self.config.options.get("area", "USA_contiguous_and_HI")
        days = int(self.config.options.get("day_range", 1))
        url = f"{BASE_URL}/{key}/{product}/{area}/{days}"
        return client.get(url, rps=self.config.rate_limit_rps, respect_robots=self.config.respect_robots).text

    def parse(self, raw: Any) -> Iterable[NormalizedEvent]:
        reader = csv.DictReader(io.StringIO(raw))
        for row in reader:
            try:
                lat = float(row["latitude"])
                lon = float(row["longitude"])
            except (KeyError, TypeError, ValueError):
                continue
            acq = f"{row.get('acq_date')} {row.get('acq_time', '0000')}"
            try:
                observed = datetime.strptime(acq, "%Y-%m-%d %H%M").replace(tzinfo=timezone.utc)
            except (ValueError, TypeError):
                observed = datetime.now(timezone.utc)
            yield NormalizedEvent(
                source=self.config.name,
                type=self.config.type,
                observed_at=observed,
                geometry={"type": "Point", "coordinates": [lon, lat]},
                title=f"Wildfire detection ({row.get('confidence', '?')} confidence)",
                description=f"brightness {row.get('bright_ti4') or row.get('brightness')} K, satellite {row.get('satellite')}",
                properties={
                    "brightness": row.get("bright_ti4") or row.get("brightness"),
                    "confidence": row.get("confidence"),
                    "acq_date": row.get("acq_date"),
                    "acq_time": row.get("acq_time"),
                    "satellite": row.get("satellite"),
                    "instrument": row.get("instrument"),
                    "frp": row.get("frp"),
                },
                external_id=f"{row.get('acq_date')}-{row.get('acq_time')}-{round(lat, 4)}-{round(lon, 4)}",
                confidence=0.8,
                raw_ref="https://firms.modaps.eosdis.nasa.gov",
                license=self.config.license,
            )
