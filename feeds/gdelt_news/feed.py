from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable

from osint_feed_sdk import Feed, HttpClient
from osint_shared.events import NormalizedEvent

BASE_URL = "https://api.gdeltproject.org/api/v2/doc/doc"


class Feed(Feed):  # type: ignore[misc, valid-type]
    def fetch(self, client: HttpClient) -> Any:
        params = {
            "query": self.config.options.get("query", "world news"),
            "mode": "artlist",
            "maxrecords": int(self.config.options.get("maxrecords", 100)),
            "format": "json",
            "timespan": self.config.options.get("timespan", "60m"),
            "sort": "datedesc",
        }
        return client.get(BASE_URL, params=params, rps=self.config.rate_limit_rps, respect_robots=self.config.respect_robots).json()

    def parse(self, raw: Any) -> Iterable[NormalizedEvent]:
        for art in raw.get("articles", []):
            lat, lon = art.get("lat"), art.get("lon")
            if lat is None or lon is None:
                continue
            seendate = art.get("seendate")
            try:
                if seendate:
                    observed = datetime.strptime(seendate, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
                else:
                    observed = datetime.now(timezone.utc)
            except (ValueError, TypeError):
                observed = datetime.now(timezone.utc)
            yield NormalizedEvent(
                source=self.config.name,
                type=self.config.type,
                observed_at=observed,
                geometry={"type": "Point", "coordinates": [float(lon), float(lat)]},
                title=art.get("title") or "News article",
                description=f"{art.get('domain')} ({art.get('sourcecountry')})",
                properties={
                    "url": art.get("url"),
                    "domain": art.get("domain"),
                    "language": art.get("language"),
                    "source_country": art.get("sourcecountry"),
                },
                external_id=art.get("url"),
                confidence=0.7,
                raw_ref=art.get("url"),
                license=self.config.license,
            )
