# OSINT Fusion Platform

A modular platform that fuses many public data feeds — geophysical events, aviation,
maritime, news, weather, wildfires, user-known locations — onto a live world map.

```
feeds/* (plugins) ──▶ worker (Celery) ──▶ pipeline ──▶ PostGIS ──▶ API (FastAPI) ──▶ web (React + MapLibre)
                         │                    │            │ SSE/Redis
                         └──── alerts ◀──────┴────────────┘
```

## Features

- **Plugin feed system** — add a source by dropping `feeds/<name>/feed.yaml` + `feed.py`; the Celery beat schedule, health dashboard and map layer appear automatically. Ships with 7 feeds: USGS earthquakes, OpenSky ADS-B, AIS vessels (aisstream.io), GDELT news, NASA FIRMS wildfires, NOAA/NWS alerts, and user known-locations.
- **Unified event model** — every feed normalizes to one schema with GeoJSON geometry, provenance (source URL + license), confidence, severity and risk score.
- **World map** — MapLibre GL with clustering, per-source layer toggles, type colors, time-window slider, keyword search, bbox queries, click-to-inspect, and a live SSE stream of new events.
- **Entity resolution** — events link to entities (aircraft by ICAO24, vessels by MMSI, POIs) with event history per entity.
- **Geofence alerts** — draw an area, add keywords; matching events create notifications (visible in the UI and published on the bus).
- **Auth & RBAC** — JWT login or API keys; roles viewer / analyst / admin; audit log of logins, exports, feed runs and admin actions.
- **Export** — GeoJSON / CSV of any filtered view (audited, analyst+).
- **Compliance built in** — robots.txt + per-host rate limits + honest User-Agent on all outbound requests, PII redaction before storage, provenance/license on every event, retention cleanup. See [docs/COMPLIANCE.md](docs/COMPLIANCE.md).

## Quickstart

```bash
cp .env.example .env        # set JWT_SECRET and OSINT_ADMIN_PASSWORD
make up                     # docker compose: db(postgis), redis, api, worker, beat, web
docker compose logs -f
# open http://localhost:5173  (admin / OSINT_ADMIN_PASSWORD)
```

## Portable mode (no Docker/Postgres/Redis)

```bash
cd web && npm install && npm run build   # build the UI once
python scripts/portable.py                # or: make portable
# open http://127.0.0.1:8000  (login: admin / <printed password>)
```

One process runs the API, the feed scheduler and the built UI, using SQLite
(`osint-portable.db`) and the in-memory event bus, so live SSE updates work.
A random admin password is generated and printed on startup unless
`OSINT_ADMIN_PASSWORD` is set. Streaming feeds (AIS) need the full stack.

Local development without Docker:

```bash
make install                # pip install -e all packages
createdb osint && psql -c "CREATE EXTENSION postgis" osint   # or use sqlite for tests
uvicorn osint_api.main:app --port 8000 &
celery -A osint_worker.celery_app worker -l info --concurrency=2 &
celery -A osint_worker.celery_app beat -l info &
cd web && npm install && npm run dev
```

Manual feed run: `python -m osint_worker.cli ingest usgs_earthquakes` (or `ingest --all`, `list`, `cleanup`).

## Architecture

| Path | What |
|---|---|
| `packages/shared` | Settings, SQLAlchemy models, unified `NormalizedEvent`, PII redaction, geo utils, scoring, event bus |
| `packages/feed_sdk` | `Feed` ABC, YAML `FeedConfig`, plugin registry, rate-limited robots-aware HTTP client |
| `packages/pipeline` | fetch→parse→redact→dedupe→score→store→entity-link→alert→publish; retention cleanup |
| `apps/api` | FastAPI: auth/RBAC, events query/export/SSE, feeds health + manual run, alerts, entities, POIs, admin/audit |
| `apps/worker` | Celery worker + beat (schedule built from the feed registry), AIS stream sessions, CLI |
| `feeds/*` | One plugin per source, each with a contract-test fixture |
| `web` | React + TypeScript + Vite + MapLibre GL |

Spatial note: events store indexed `lon`/`lat` plus the full GeoJSON geometry; bbox
queries are plain indexed SQL and exact geometry ops (geofence alerts) use shapely.
On Postgres you can add a GIST index on a generated geography column later without
changing the API.

## API overview

All endpoints under `/api`, auth via `Authorization: Bearer <jwt>` or `X-API-Key`.

- `POST /api/auth/login`, `GET /api/auth/me`
- `GET /api/events?bbox=w,s,e,n&since=&until=&source=&type=&q=&limit=` → GeoJSON FeatureCollection
- `GET /api/events/stream` → SSE live stream (accepts `?token=` for EventSource)
- `GET /api/events/export?format=geojson|csv&...` (analyst+, audited)
- `GET /api/feeds`, `GET /api/feeds/{name}`, `POST /api/feeds/{name}/run` (analyst+)
- `GET/POST/DELETE /api/alerts`, `GET /api/notifications`, `POST /api/notifications/{id}/read`
- `GET /api/entities`, `GET /api/entities/{id}/events`
- `GET/POST /api/poi`, `DELETE /api/poi/{id}` (analyst+)
- `GET /api/admin/stats|users|audit`, `POST /api/admin/users`, `POST /api/admin/cleanup`, `POST /api/admin/api-keys` (admin)
- `GET /api/health`

## Map tiles

Default is OSM raster tiles. For fully offline/air-gapped use, build a PMTiles
file and point `VITE_MAP_STYLE_URL` at a style JSON that references it
(`"sources": {"pmtiles": {"type": "vector", "url": "pmtiles:///tiles.pmtiles"}}`).

## Testing

```bash
make test          # pytest: shared units, feed contract tests, pipeline, API (SQLite + memory bus)
cd web && npm run build   # typecheck + bundle
```

## Adding a feed

See [docs/FEED_AUTHORING.md](docs/FEED_AUTHORING.md). Short version: create
`feeds/my_source/feed.yaml` + `feed.py` implementing `Feed`, add a fixture, and the
scheduler, health view and map layer pick it up automatically.

## Ethics

Public/aggregated data only, robots.txt and rate limits respected, PII redacted,
provenance kept, retention enforced, no features for locating private individuals.
Full details in [docs/COMPLIANCE.md](docs/COMPLIANCE.md).

## License

MIT
