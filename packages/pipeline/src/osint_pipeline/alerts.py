from __future__ import annotations

import json

from osint_shared.bus import publish
from osint_shared.models import Alert, Event, Notification
from shapely.geometry import shape
from sqlalchemy import select
from sqlalchemy.orm import Session


def _matches(alert: Alert, event: Event) -> bool:
    if alert.sources and event.source not in alert.sources:
        return False
    if alert.types and event.type not in alert.types:
        return False
    if alert.keywords:
        haystack = f"{event.title or ''} {event.description or ''}".lower()
        if not any(kw.lower() in haystack for kw in alert.keywords):
            return False
    if not alert.geometry or not event.geom_geojson:
        return False
    return shape(alert.geometry).intersects(shape(event.geom_geojson))


def evaluate_alerts(session: Session, event: Event, redis_url: str | None, channel: str) -> int:
    """Create notifications for every active alert that matches the stored event."""
    alerts = session.execute(select(Alert).where(Alert.active.is_(True))).scalars().all()
    created = 0
    for alert in alerts:
        if _matches(alert, event):
            session.add(Notification(user_id=alert.user_id, alert_id=alert.id, event_id=event.id))
            created += 1
            publish(
                redis_url,
                channel,
                json.dumps(
                    {
                        "alert_id": alert.id,
                        "alert_name": alert.name,
                        "event_id": event.id,
                        "title": event.title,
                        "source": event.source,
                        "type": event.type,
                        "observed_at": event.observed_at.isoformat(),
                    }
                ),
            )
    return created
