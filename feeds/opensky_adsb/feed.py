from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Iterable

from osint_feed_sdk import Feed, HttpClient
from osint_shared.events import NormalizedEvent

# OpenSky states array field order (v1 API)
FIELDS = [
    "icao24", "callsign", "origin_country", "time_position", "last_contact",
    "lon", "lat", "baro_altitude", "on_ground", "velocity", "true_track",
    "vertical_rate", "sensors", "geo_altitude", "squawk", "spi", "position_source",
]


class Feed(Feed):  # type: ignore[misc, valid-type]
    def fetch(self, client: HttpClient) -> Any:
        auth = None
        user = os.environ.get(self.config.options.get("auth_env_user", ""), "")
        password = os.environ.get(self.config.options.get("auth_env_pass", ""), "")
        if user and password:
            auth = (user, password)
        return client.get(self.config.url, rps=self.config.rate_limit_rps, respect_robots=self.config.respect_robots, auth=auth).json()

    def parse(self, raw: Any) -> Iterable[NormalizedEvent]:
        states = raw.get("states") or []
        server_time = raw.get("time")
        for state in states:
            if not state or len(state) < 11:
                continue
            rec = dict(zip(FIELDS, state))
            lon, lat = rec.get("lon"), rec.get("lat")
            if lon is None or lat is None:
                continue  # aircraft without a position fix
            icao = (rec.get("icao24") or "").strip().lower()
            callsign = (rec.get("callsign") or "").strip() or icao or "unknown"
            ts = rec.get("time_position") or rec.get("last_contact") or server_time
            observed = datetime.fromtimestamp(ts, tz=timezone.utc) if ts else datetime.now(timezone.utc)
            yield NormalizedEvent(
                source=self.config.name,
                type=self.config.type,
                observed_at=observed,
                geometry={"type": "Point", "coordinates": [float(lon), float(lat)]},
                title=f"Aircraft {callsign}",
                description=f"{rec.get('origin_country') or 'unknown origin'}, alt {rec.get('baro_altitude')} m",
                properties={
                    "icao24": icao,
                    "callsign": callsign,
                    "origin_country": rec.get("origin_country"),
                    "altitude_m": rec.get("baro_altitude"),
                    "velocity_mps": rec.get("velocity"),
                    "on_ground": bool(rec.get("on_ground")),
                },
                external_id=icao or None,
                confidence=0.9,
                raw_ref="https://opensky-network.org",
                license=self.config.license,
                entity_kind="aircraft",
                entity_key=icao or None,
            )
