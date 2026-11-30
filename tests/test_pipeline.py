from datetime import datetime, timedelta, timezone

from osint_pipeline import process_events
from osint_pipeline.ingest import cleanup_retention
from osint_shared.events import NormalizedEvent
from osint_shared.models import Alert, Entity, Event, Notification
from sqlalchemy import select


def ev(**kw) -> NormalizedEvent:
    base = dict(
        source="unit_test",
        type="earthquake",
        observed_at=datetime.now(timezone.utc),
        geometry={"type": "Point", "coordinates": [-122.5, 37.8]},
        title="M6.1 test quake",
        properties={"mag": 6.1},
        external_id="quake-1",
    )
    base.update(kw)
    return NormalizedEvent(**base)


def test_process_events_stores_dedupes_and_publishes(settings, db_factory):
    published = []
    stats = process_events([ev()], db_factory, settings, publisher=lambda ch, msg: published.append((ch, msg)))
    assert stats.fetched == 1 and stats.stored == 1 and stats.duplicates == 0
    assert len(published) == 1 and published[0][0] == settings.CHANNEL_EVENTS

    stats2 = process_events([ev()], db_factory, settings, publisher=lambda ch, msg: published.append((ch, msg)))
    assert stats2.stored == 0 and stats2.duplicates == 1

    with db_factory() as s:
        rows = s.execute(select(Event)).scalars().all()
        assert len(rows) == 1
        assert rows[0].severity == "high"  # mag 6.1 scored
        assert rows[0].lon == -122.5 and rows[0].lat == 37.8


def test_process_events_redacts_pii(settings, db_factory):
    e = ev(title="call +1 (415) 555-1234 now", properties={"mag": 5.0, "phone": "4155551234", "note": "mail a@b.co"})
    process_events([e], db_factory, settings, publisher=lambda c, m: None)
    with db_factory() as s:
        row = s.execute(select(Event)).scalar_one()
        assert "415" not in row.title
        assert row.properties["phone"] == "[REDACTED]"
        assert "a@b.co" not in row.properties["note"]


def test_entity_linking(settings, db_factory):
    aircraft = ev(
        type="aircraft",
        title="Aircraft ABC",
        external_id="abc123",
        entity_kind="aircraft",
        entity_key="abc123",
        properties={"icao24": "abc123", "callsign": "ABC"},
        geometry={"type": "Point", "coordinates": [2.0, 48.0]},
    )
    process_events([aircraft], db_factory, settings, publisher=lambda c, m: None)
    with db_factory() as s:
        ents = s.execute(select(Entity)).scalars().all()
        assert len(ents) == 1
        assert ents[0].kind == "aircraft" and ents[0].entity_key == "abc123"
        assert ents[0].event_count == 1
        assert ents[0].name == "ABC"
        row = s.execute(select(Event)).scalar_one()
        assert row.entity_id == ents[0].id


def test_alert_evaluation_creates_notification(settings, db_factory):
    with db_factory() as s:
        s.add(
            Alert(
                user_id=1,
                name="SF bay",
                geometry={"type": "Polygon", "coordinates": [[[-123, 37], [-122, 37], [-122, 38], [-123, 38], [-123, 37]]]},
                keywords=["quake"],
                sources=[],
                types=[],
            )
        )
        s.commit()
    stats = process_events([ev()], db_factory, settings, publisher=lambda c, m: None)
    assert stats.alerts_triggered == 1
    with db_factory() as s:
        assert s.execute(select(Notification)).scalar_one() is not None


def test_alert_outside_geofence_no_notification(settings, db_factory):
    with db_factory() as s:
        s.add(
            Alert(
                user_id=1,
                name="Tokyo",
                geometry={"type": "Polygon", "coordinates": [[[139, 35], [140, 35], [140, 36], [139, 36], [139, 35]]]},
                keywords=[],
                sources=[],
                types=[],
            )
        )
        s.commit()
    stats = process_events([ev()], db_factory, settings, publisher=lambda c, m: None)
    assert stats.alerts_triggered == 0
    with db_factory() as s:
        assert s.execute(select(Notification)).first() is None


def test_retention_cleanup(settings, db_factory):
    old = ev(external_id="old-1", observed_at=datetime.now(timezone.utc) - timedelta(days=200))
    process_events([old], db_factory, settings, publisher=lambda c, m: None)
    result = cleanup_retention(db_factory, retention_days=90)
    assert result["events_deleted"] == 1
    with db_factory() as s:
        assert s.execute(select(Event)).first() is None
