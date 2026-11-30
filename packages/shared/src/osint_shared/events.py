from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from .geo import centroid_of


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class NormalizedEvent(BaseModel):
    """The single schema every feed normalizes into. The map and API only ever see this."""

    source: str
    type: str  # earthquake | wildfire | aircraft | vessel | news | weather_alert | threat_intel | poi | other
    observed_at: datetime
    geometry: dict[str, Any]  # GeoJSON geometry
    title: str
    description: str | None = None
    properties: dict[str, Any] = Field(default_factory=dict)
    external_id: str | None = None
    confidence: float = 0.5
    severity: str | None = None
    risk_score: float | None = None
    raw_ref: str | None = None
    license: str | None = None
    fetched_at: datetime = Field(default_factory=utcnow)
    entity_kind: str | None = None
    entity_key: str | None = None

    def dedupe_key(self) -> str:
        """Stable identity for an event: external id when available, else
        source+type+rounded location+1-minute time bucket."""
        if self.external_id:
            basis = f"{self.source}|{self.type}|{self.external_id}"
        else:
            lon, lat = centroid_of(self.geometry)
            bucket = int(self.observed_at.timestamp() // 60)
            basis = f"{self.source}|{self.type}|{round(lon, 3)},{round(lat, 3)}|{bucket}"
        return hashlib.sha256(basis.encode("utf-8")).hexdigest()

    def to_feature(self, event_id: int | None = None) -> dict[str, Any]:
        props: dict[str, Any] = dict(self.properties)
        props.update(
            {
                "id": event_id,
                "source": self.source,
                "type": self.type,
                "observed_at": self.observed_at.isoformat(),
                "title": self.title,
                "description": self.description,
                "severity": self.severity,
                "risk_score": self.risk_score,
                "confidence": self.confidence,
                "external_id": self.external_id,
                "raw_ref": self.raw_ref,
                "license": self.license,
                "fetched_at": self.fetched_at.isoformat(),
            }
        )
        return {"type": "Feature", "id": event_id, "geometry": self.geometry, "properties": props}
