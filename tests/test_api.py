from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from osint_api.main import create_app
from osint_pipeline import process_events
from osint_shared.events import NormalizedEvent


@pytest.fixture()
def client(settings):
    app = create_app(settings)
    with TestClient(app) as c:
        yield c, app


def auth_headers(client) -> dict:
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "test-admin-password"})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def seed_event(app, **kw):
    base = dict(
        source="unit_test",
        type="earthquake",
        observed_at=datetime(2024, 10, 27, 12, 0, tzinfo=timezone.utc),
        geometry={"type": "Point", "coordinates": [-122.5, 37.8]},
        title="M5.5 test quake",
        properties={"mag": 5.5},
        external_id="1",
    )
    base.update(kw)
    base["external_id"] = f"api-{base['external_id']}"
    settings = app.state.settings
    process_events([NormalizedEvent(**base)], app.state.session_factory, settings, publisher=lambda c, m: None)


def test_health(client):
    c, _ = client
    assert c.get("/api/health").status_code == 200


def test_auth_required(client):
    c, _ = client
    assert c.get("/api/events").status_code == 401
    bad = c.post("/api/auth/login", json={"username": "admin", "password": "wrong-password"})
    assert bad.status_code == 401


def test_events_flow(client):
    c, app = client
    h = auth_headers(c)
    seed_event(app, external_id="a1")
    seed_event(
        app,
        external_id="a2",
        geometry={"type": "Point", "coordinates": [139.7, 35.7]},
        title="Tokyo quake",
        properties={"mag": 4.0},
    )

    resp = c.get("/api/events", headers=h)
    assert resp.status_code == 200
    fc = resp.json()
    assert fc["type"] == "FeatureCollection" and len(fc["features"]) == 2

    resp = c.get("/api/events", headers=h, params={"bbox": "-130,30,-100,45"})
    assert len(resp.json()["features"]) == 1
    assert resp.json()["features"][0]["properties"]["external_id"] == "api-a1"

    resp = c.get("/api/events", headers=h, params={"q": "tokyo"})
    assert len(resp.json()["features"]) == 1

    resp = c.get("/api/events", headers=h, params={"type": "wildfire"})
    assert len(resp.json()["features"]) == 0

    eid = fc["features"][0]["properties"]["id"]
    assert c.get(f"/api/events/{eid}", headers=h).status_code == 200


def test_rbac_export_requires_analyst(client, settings):
    c, app = client
    h = auth_headers(c)  # admin
    seed_event(app, external_id="rbac1")
    resp = c.get("/api/events/export", headers=h, params={"format": "geojson"})
    assert resp.status_code == 200 and resp.json()["count"] == 1
    # viewer cannot export or run feeds
    c.post("/api/admin/users", headers=h, json={"username": "viewer1", "password": "viewer-password", "role": "viewer"})
    login_resp = c.post("/api/auth/login", json={"username": "viewer1", "password": "viewer-password"})
    vh = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}
    assert c.get("/api/events/export", headers=vh).status_code == 403
    assert c.post("/api/feeds/usgs_earthquakes/run", headers=vh).status_code == 403
    assert c.get("/api/admin/stats", headers=vh).status_code == 403
    # viewer can read events
    assert c.get("/api/events", headers=vh).status_code == 200


def test_feeds_list_and_audit(client):
    c, _ = client
    h = auth_headers(c)
    resp = c.get("/api/feeds", headers=h)
    assert resp.status_code == 200
    names = {f["name"] for f in resp.json()}
    assert "usgs_earthquakes" in names
    audit = c.get("/api/admin/audit", headers=h)
    actions = {a["action"] for a in audit.json()}
    assert "login.success" in actions


def test_alerts_crud(client):
    c, _ = client
    h = auth_headers(c)
    poly = {"type": "Polygon", "coordinates": [[[-123, 37], [-122, 37], [-122, 38], [-123, 38], [-123, 37]]]}
    resp = c.post("/api/alerts", headers=h, json={"name": "bay", "geometry": poly, "keywords": ["quake"], "sources": [], "types": []})
    assert resp.status_code == 201
    aid = resp.json()["id"]
    assert any(a["id"] == aid for a in c.get("/api/alerts", headers=h).json())
    assert c.delete(f"/api/alerts/{aid}", headers=h).status_code == 204
    assert c.get("/api/alerts", headers=h).json() == []


def test_poi_create_and_list(client):
    c, app = client
    h = auth_headers(c)
    resp = c.post("/api/poi", headers=h, json={"name": "Test HQ", "lon": -0.12, "lat": 51.5, "kind": "office"})
    assert resp.status_code == 201, resp.text
    pois = c.get("/api/poi", headers=h).json()
    assert any(f["properties"]["title"] == "Test HQ" for f in pois["features"])
