from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable

from osint_feed_sdk import Feed, HttpClient
from osint_shared.events import NormalizedEvent


class Feed(Feed):  # type: ignore[misc, valid-type]
    def fetch(self, client: HttpClient) -> Any:
        # api.weather.gov requires a descriptive User-Agent; HttpClient sends settings.USER_AGENT.
        headers = {"Accept": "application/geo+json", **self.config.headers}
        return client.get(
            self.config.url,
            headers=headers,
            rps=self.config.rate_limit_rps,
            respect_robots=self.config.respect_robots,
        ).json()

    def parse(self, raw: Any) -> Iterable[NormalizedEvent]:
        for feat in raw.get("features", []):
            props = feat.get("properties", {})
            geom = feat.get("geometry")
            if not geom or not geom.get("coordinates"):
                continue
            onset = props.get("onset") or props.get("effective") or props.get("sent")
            try:
                observed = datetime.fromisoformat(onset.replace("Z", "+00:00")) if onset else datetime.now(timezone.utc)
            except (ValueError, TypeError):
                observed = datetime.now(timezone.utc)
            event_name = props.get("event") or "Weather alert"
            headline = props.get("headline") or event_name
            yield NormalizedEvent(
                source=self.config.name,
                type=self.config.type,
                observed_at=observed,
                geometry=geom,
                title=headline[:300],
                description=(props.get("description") or "")[:2000],
                properties={
                    "event": event_name,
                    "severity": props.get("severity"),
                    "urgency": props.get("urgency"),
                    "certainty": props.get("certainty"),
                    "area": props.get("areaDesc"),
                    "sender": props.get("senderName"),
                    "expires": props.get("expires"),
                },
                external_id=props.get("id"),
                confidence=0.9,
                raw_ref=props.get("id") if str(props.get("id", "")).startswith("http") else None,
                license=self.config.license,
            )
