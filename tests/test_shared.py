from datetime import datetime, timezone

from osint_shared.events import NormalizedEvent
from osint_shared.geo import centroid_of, haversine_km, parse_bbox
from osint_shared.pii import redact_properties, redact_text
from osint_shared.scoring import assess


def make_event(**kw) -> NormalizedEvent:
    base = dict(
        source="test",
        type="other",
        observed_at=datetime(2024, 10, 27, 12, 0, tzinfo=timezone.utc),
        geometry={"type": "Point", "coordinates": [-122.5, 37.8]},
        title="test event",
    )
    base.update(kw)
    return NormalizedEvent(**base)


def test_dedupe_key_uses_external_id():
    a = make_event(external_id="X1")
    b = make_event(external_id="X1")
    c = make_event(external_id="X2")
    assert a.dedupe_key() == b.dedupe_key()
    assert a.dedupe_key() != c.dedupe_key()


def test_dedupe_key_location_time_bucket():
    a = make_event()
    b = make_event()  # same minute bucket -> same key
    c = make_event(observed_at=datetime(2024, 10, 27, 12, 5, tzinfo=timezone.utc))
    d = make_event(geometry={"type": "Point", "coordinates": [10.0, 10.0]})
    assert a.dedupe_key() == b.dedupe_key()
    assert a.dedupe_key() != c.dedupe_key()
    assert a.dedupe_key() != d.dedupe_key()


def test_to_feature_shape():
    f = make_event(external_id="E1", severity="high", risk_score=80.0).to_feature(event_id=7)
    assert f["type"] == "Feature"
    assert f["id"] == 7
    assert f["geometry"]["coordinates"] == [-122.5, 37.8]
    assert f["properties"]["source"] == "test"
    assert f["properties"]["external_id"] == "E1"


def test_redact_text():
    out = redact_text("contact bob@example.com or +1 (415) 555-1234, ssn 123-45-6789, card 4111 1111 1111 1111")
    assert "bob@example.com" not in out
    assert "415" not in out
    assert "123-45-6789" not in out
    assert "4111" not in out
    assert "[REDACTED:email]" in out


def test_redact_properties_keys_and_nested():
    props = {
        "phone": "+1 415 555 1234",
        "notes": "email me at a@b.co",
        "nested": {"api_key": "secret", "ok": 1},
        "list": ["call 212-555-0000"],
    }
    out = redact_properties(props)
    assert out["phone"] == "[REDACTED]"
    assert out["nested"]["api_key"] == "[REDACTED]"
    assert out["nested"]["ok"] == 1
    assert "a@b.co" not in out["notes"]
    assert "212" not in out["list"][0]


def test_parse_bbox():
    assert parse_bbox("-10,35,10,55") == (-10.0, 35.0, 10.0, 55.0)
    for bad in ["1,2,3", "x,y,z,w", "-200,0,0,0"]:
        try:
            parse_bbox(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad}")


def test_centroid_and_haversine():
    poly = {"type": "Polygon", "coordinates": [[[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]]]}
    lon, lat = centroid_of(poly)
    assert (lon, lat) == (1.0, 1.0)
    assert 100 < haversine_km(0, 0, 0, 1) < 120  # ~111 km per degree latitude


def test_assess_earthquake_and_weather():
    eq = make_event(type="earthquake", properties={"mag": 7.5})
    sev, risk = assess(eq)
    assert sev == "critical" and risk >= 90
    wx = make_event(type="weather_alert", properties={"severity": "Extreme"})
    assert assess(wx)[0] == "critical"
    other = make_event(type="poi")
    assert assess(other)[0] == "low"
