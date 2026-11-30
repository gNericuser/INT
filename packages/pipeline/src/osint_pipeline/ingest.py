"""Ingestion pipeline: fetch -> parse -> redact -> dedupe -> score -> store ->
entity-link -> alert -> publish. Used by the Celery worker (scheduled feeds)
and by the API (manual feed runs)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable, Iterable

from osint_feed_sdk import registry
from osint_feed_sdk.http import HttpClient
from osint_shared.bus import publish
from osint_shared.config import Settings
from osint_shared.events import NormalizedEvent
from osint_shared.geo import centroid_of
from osint_shared.models import Entity, Event, FeedHealth
from osint_shared.pii import redact_properties, redact_text
from osint_shared.scoring import assess
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from .alerts import evaluate_alerts


@dataclass
class IngestStats:
    source: str
    fetched: int = 0
    stored: int = 0
    duplicates: int = 0
    rejected: int = 0
    alerts_triggered: int = 0
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "source": self.source,
            "fetched": self.fetched,
            "stored": self.stored,
            "duplicates": self.duplicates,
            "rejected": self.rejected,
            "alerts_triggered": self.alerts_triggered,
            "errors": self.errors,
        }


ENTITY_KEY_PROPERTIES = {
    "aircraft": "icao24",
    "vessel": "mmsi",
    "poi": "poi_id",
}


def link_entity(session: Session, event: Event, raw: NormalizedEvent) -> Entity | None:
    kind = raw.entity_kind
    key = raw.entity_key
    if not kind and event.type in ENTITY_KEY_PROPERTIES:
        kind = event.type
        key = str(raw.properties.get(ENTITY_KEY_PROPERTIES[event.type]) or "") or None
    if not kind or not key:
        return None
    entity = session.execute(
        select(Entity).where(Entity.kind == kind, Entity.entity_key == key)
    ).scalar_one_or_none()
    if entity is None:
        entity = Entity(kind=kind, entity_key=key, identifiers={kind: key})
        session.add(entity)
        session.flush()
    name = raw.properties.get("callsign") or raw.properties.get("name") or raw.properties.get("place")
    if name and not entity.name:
        entity.name = str(name)[:256]
    entity.last_seen = event.observed_at
    if event.observed_at < entity.first_seen:
        entity.first_seen = event.observed_at
    entity.event_count += 1
    event.entity_id = entity.id
    return entity


def _to_row(raw: NormalizedEvent) -> Event:
    lon, lat = centroid_of(raw.geometry)
    severity, risk = assess(raw)
    return Event(
        dedupe_key=raw.dedupe_key(),
        source=raw.source,
        type=raw.type,
        observed_at=raw.observed_at,
        lon=lon,
        lat=lat,
        geom_geojson=raw.geometry,
        title=redact_text(raw.title)[:2000],
        description=redact_text(raw.description) if raw.description else None,
        properties=redact_properties(raw.properties),
        external_id=raw.external_id,
        confidence=raw.confidence,
        severity=raw.severity or severity,
        risk_score=raw.risk_score if raw.risk_score is not None else risk,
        raw_ref=raw.raw_ref,
        license=raw.license,
        fetched_at=raw.fetched_at,
    )


def process_events(
    events: Iterable[NormalizedEvent],
    factory: sessionmaker[Session],
    settings: Settings,
    publisher: Callable[[str, str], None] | None = None,
) -> IngestStats:
    """Run the store/notify stages over normalized events. `publisher(channel, message)`
    defaults to the shared bus."""
    stats = IngestStats(source="inline")
    pub = publisher or (lambda ch, msg: publish(settings.REDIS_URL if settings.BROKER == "redis" else None, ch, msg))
    with factory() as session:
        for raw in events:
            stats.fetched += 1
            try:
                row = _to_row(raw)
            except Exception as exc:  # malformed geometry etc.
                stats.rejected += 1
                stats.errors.append(f"normalize: {exc}")
                continue
            stats.source = raw.source
            exists = session.execute(select(Event.id).where(Event.dedupe_key == row.dedupe_key)).first()
            if exists:
                stats.duplicates += 1
                continue
            try:
                with session.begin_nested():
                    session.add(row)
                    session.flush()
            except IntegrityError:
                stats.duplicates += 1
                continue
            link_entity(session, row, raw)
            redis_url = settings.REDIS_URL if settings.BROKER == "redis" else None
            stats.alerts_triggered += evaluate_alerts(session, row, redis_url, settings.CHANNEL_NOTIFICATIONS)
            pub(settings.CHANNEL_EVENTS, json.dumps(row_to_feature(row)))
            stats.stored += 1
        session.commit()
    return stats


def row_to_feature(row: Event) -> dict:
    props = dict(row.properties or {})
    props.update(
        {
            "id": row.id,
            "source": row.source,
            "type": row.type,
            "observed_at": row.observed_at.isoformat(),
            "title": row.title,
            "description": row.description,
            "severity": row.severity,
            "risk_score": row.risk_score,
            "confidence": row.confidence,
            "external_id": row.external_id,
            "raw_ref": row.raw_ref,
            "license": row.license,
            "fetched_at": row.fetched_at.isoformat(),
            "entity_id": row.entity_id,
        }
    )
    return {"type": "Feature", "id": row.id, "geometry": row.geom_geojson, "properties": props}


def _update_health(session: Session, source: str, status: str, error: str | None, stored: int) -> None:
    now = datetime.now(timezone.utc)
    health = session.execute(select(FeedHealth).where(FeedHealth.source == source)).scalar_one_or_none()
    if health is None:
        health = FeedHealth(source=source)
        session.add(health)
    health.status = status
    health.last_run = now
    health.last_error = error
    health.events_ingested = (health.events_ingested or 0) + stored
    if status == "ok":
        health.last_success = now
    health.updated_at = now


def ingest_feed_by_name(
    name: str,
    factory: sessionmaker[Session],
    settings: Settings,
    client: HttpClient | None = None,
) -> dict:
    """Fetch and ingest one feed by name. Returns stats dict."""
    config, feed = registry.load(name)
    own_client = client is None
    client = client or HttpClient(settings, default_rps=config.rate_limit_rps, respect_robots=config.respect_robots)
    try:
        if not config.enabled:
            with factory() as session:
                _update_health(session, config.name, "disabled", None, 0)
                session.commit()
            return {"source": config.name, "status": "disabled"}
        events = feed.run(client)
        stats = process_events(events, factory, settings)
        with factory() as session:
            _update_health(session, config.name, "ok" if not stats.errors else "error", "; ".join(stats.errors) or None, stats.stored)
            session.commit()
        result = stats.as_dict()
        result["status"] = "ok" if not stats.errors else "error"
        return result
    except Exception as exc:
        with factory() as session:
            _update_health(session, config.name, "error", str(exc), 0)
            session.commit()
        return {"source": config.name, "status": "error", "error": str(exc)}
    finally:
        if own_client:
            client.close()


def cleanup_retention(factory: sessionmaker[Session], retention_days: int) -> dict:
    """Delete events (and their notifications) older than retention_days. GDPR-style
    retention/deletion is a platform requirement, not an afterthought."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    with factory() as session:
        old_ids = select(Event.id).where(Event.observed_at < cutoff)
        from osint_shared.models import Notification

        n_deleted = session.execute(delete(Notification).where(Notification.event_id.in_(old_ids))).rowcount
        e_deleted = session.execute(delete(Event).where(Event.observed_at < cutoff)).rowcount
        session.commit()
    return {"events_deleted": e_deleted, "notifications_deleted": n_deleted, "cutoff": cutoff.isoformat()}


def feed_health_snapshot(factory: sessionmaker[Session]) -> list[dict]:
    with factory() as session:
        rows = session.execute(select(FeedHealth)).scalars().all()
        return [
            {
                "source": r.source,
                "status": r.status,
                "last_run": r.last_run.isoformat() if r.last_run else None,
                "last_success": r.last_success.isoformat() if r.last_success else None,
                "last_error": r.last_error,
                "events_ingested": r.events_ingested,
            }
            for r in rows
        ]


def count_events(factory: sessionmaker[Session]) -> int:
    with factory() as session:
        return session.execute(select(func.count(Event.id))).scalar_one()
