from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from osint_feed_sdk import Feed, HttpClient
from osint_shared.events import NormalizedEvent


class Feed(Feed):  # type: ignore[misc, valid-type]
    """Reads user-maintained known locations from a GeoJSON file. This is the
    'known location' feed: drop points/areas into data/known_locations.geojson
    (or create them via POST /api/poi) and they appear on the map."""

    def _path(self) -> Path:
        raw = self.config.options.get("path", "data/known_locations.geojson")
        p = Path(raw)
        return p if p.is_absolute() else (Path(os.environ.get("OSINT_FEEDS_DIR", "feeds")).parent / raw)

    def fetch(self, client: HttpClient) -> Any:
        path = self._path()
        if not path.is_file():
            return {"type": "FeatureCollection", "features": []}
        return json.loads(path.read_text(encoding="utf-8"))

    def parse(self, raw: Any) -> Iterable[NormalizedEvent]:
        for feat in raw.get("features", []):
            geom = feat.get("geometry")
            if not geom or not geom.get("coordinates"):
                continue
            props = feat.get("properties", {})
            name = props.get("name") or "Known location"
            yield NormalizedEvent(
                source=self.config.name,
                type=self.config.type,
                observed_at=datetime.now(timezone.utc),
                geometry=geom,
                title=name,
                description=props.get("description"),
                properties={
                    "kind": props.get("kind", "poi"),
                    "poi_id": props.get("id") or name.lower().replace(" ", "-"),
                    **{k: v for k, v in props.items() if k not in ("name", "description", "kind", "id")},
                },
                external_id=props.get("id") or f"poi-{name.lower().replace(' ', '-')}",
                confidence=1.0,
                license=self.config.license,
                entity_kind="poi",
                entity_key=props.get("id") or name.lower().replace(" ", "-"),
            )
