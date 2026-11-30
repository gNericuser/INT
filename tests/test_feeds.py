import json
from pathlib import Path

from osint_feed_sdk import discover, load

FEEDS = Path(__file__).resolve().parent.parent / "feeds"


def fixture(feed: str, name: str):
    return (FEEDS / feed / "tests" / "fixtures" / name).read_text(encoding="utf-8")


def test_registry_discovers_all_feeds():
    names = {c.name for c in discover()}
    assert {
        "usgs_earthquakes",
        "opensky_adsb",
        "aisstream_vessels",
        "gdelt_news",
        "nasa_firms",
        "nws_alerts",
        "known_locations",
    } <= names


def test_usgs_parse():
    cfg, feed = load("usgs_earthquakes")
    events = list(feed.parse(json.loads(fixture("usgs_earthquakes", "sample.geojson"))))
    assert len(events) == 2
    assert events[0].type == "earthquake"
    assert events[0].geometry["coordinates"] == [-122.5, 37.8]
    assert events[0].external_id == "us7000abcd"
    assert events[0].properties["mag"] == 5.1
    assert "M5.1" in events[0].title
    assert events[1].properties["tsunami"] is True
    assert all(e.source == "usgs_earthquakes" for e in events)


def test_opensky_parse_skips_positionless():
    cfg, feed = load("opensky_adsb")
    events = list(feed.parse(json.loads(fixture("opensky_adsb", "sample.json"))))
    assert len(events) == 2
    assert events[0].properties["icao24"] == "abc123"
    assert events[0].entity_kind == "aircraft"
    assert events[0].entity_key == "abc123"
    assert events[0].geometry["coordinates"] == [-122.4, 37.6]


def test_gdelt_parse_skips_unlocated():
    cfg, feed = load("gdelt_news")
    events = list(feed.parse(json.loads(fixture("gdelt_news", "sample.json"))))
    assert len(events) == 1
    assert events[0].geometry["coordinates"] == [-77.03, 38.9]
    assert events[0].external_id == "https://example.com/story-1"


def test_firms_parse_csv():
    cfg, feed = load("nasa_firms")
    events = list(feed.parse(fixture("nasa_firms", "sample.csv")))
    assert len(events) == 2
    assert events[0].type == "wildfire"
    assert events[0].geometry["coordinates"] == [-122.4, 37.8]
    assert events[0].properties["confidence"] == "high"


def test_nws_parse_polygon():
    cfg, feed = load("nws_alerts")
    events = list(feed.parse(json.loads(fixture("nws_alerts", "sample.geojson"))))
    assert len(events) == 1
    assert events[0].geometry["type"] == "Polygon"
    assert events[0].properties["event"] == "Flood Warning"
    assert events[0].properties["severity"] == "Severe"


def test_ais_parse_message():
    cfg, feed = load("aisstream_vessels")
    events = list(feed.parse_message(json.loads(fixture("aisstream_vessels", "sample.json"))))
    assert len(events) == 1
    assert events[0].type == "vessel"
    assert events[0].entity_kind == "vessel"
    assert events[0].entity_key == "366999999"
    assert events[0].geometry["coordinates"] == [-122.4, 37.8]


def test_known_locations_parse():
    cfg, feed = load("known_locations")
    events = list(feed.parse(json.loads(fixture("known_locations", "sample.geojson"))))
    assert len(events) == 2
    assert all(e.type == "poi" for e in events)
    assert events[0].external_id == "poi-london"
    assert events[1].geometry["type"] == "Polygon"
