from __future__ import annotations

import asyncio
import csv
import io
import json
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from osint_shared import bus
from osint_shared.geo import parse_bbox
from osint_shared.models import Event, User
from sqlalchemy import or_, select

from ..audit import write_audit
from ..deps import SessionDep, SettingsDep
from ..security import CurrentUser, require_role

router = APIRouter(prefix="/api/events", tags=["events"])


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def query_events(
    session,
    *,
    bbox: str | None,
    since: datetime | None,
    until: datetime | None,
    sources: list[str] | None,
    types: list[str] | None,
    q: str | None,
    entity_id: int | None,
    limit: int,
    offset: int,
) -> list[Event]:
    stmt = select(Event)
    if bbox:
        w, s, e, n = parse_bbox(bbox)
        stmt = stmt.where(Event.lon >= w, Event.lon <= e, Event.lat >= s, Event.lat <= n)
    if since:
        stmt = stmt.where(Event.observed_at >= since)
    if until:
        stmt = stmt.where(Event.observed_at <= until)
    if sources:
        stmt = stmt.where(Event.source.in_(sources))
    if types:
        stmt = stmt.where(Event.type.in_(types))
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Event.title.ilike(like), Event.description.ilike(like)))
    if entity_id is not None:
        stmt = stmt.where(Event.entity_id == entity_id)
    stmt = stmt.order_by(Event.observed_at.desc()).limit(limit).offset(offset)
    return list(session.execute(stmt).scalars().all())


def _feature(row: Event) -> dict:
    from osint_pipeline.ingest import row_to_feature

    return row_to_feature(row)


def _collection(rows: list[Event]) -> dict:
    return {"type": "FeatureCollection", "features": [_feature(r) for r in rows]}


@router.get("/stream")
async def stream_events(
    request: Request,
    user: CurrentUser,
    settings: SettingsDep,
    bbox: Annotated[str | None, Query()] = None,
    source: Annotated[str | None, Query()] = None,
    type: Annotated[str | None, Query()] = None,
) -> StreamingResponse:
    """Server-sent events: live normalized events as they are ingested."""
    redis_url = settings.REDIS_URL if settings.BROKER == "redis" else None
    source_set = set(source.split(",")) if source else None
    type_set = set(type.split(",")) if type else None
    bbox_t = parse_bbox(bbox) if bbox else None

    async def gen():
        yield "retry: 5000\n\n"
        agen = bus.subscribe(redis_url, settings.CHANNEL_EVENTS)
        while True:
            if await request.is_disconnected():
                break
            try:
                msg = await asyncio.wait_for(agen.__anext__(), timeout=25.0)
            except StopAsyncIteration:
                break
            except asyncio.TimeoutError:
                yield ": ping\n\n"
                continue
            feat = json.loads(msg)
            props = feat.get("properties", {})
            if source_set and props.get("source") not in source_set:
                continue
            if type_set and props.get("type") not in type_set:
                continue
            if bbox_t:
                geom = feat.get("geometry") or {}
                coords = geom.get("coordinates") or []
                lon, lat = (coords + [None, None])[:2]
                if lon is None or not (bbox_t[0] <= lon <= bbox_t[2] and bbox_t[1] <= lat <= bbox_t[3]):
                    continue
            yield f"data: {json.dumps(feat)}\n\n"

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/export")
def export_events(
    request: Request,
    user: Annotated[User, Depends(require_role("analyst"))],
    session: SessionDep,
    settings: SettingsDep,
    bbox: Annotated[str | None, Query()] = None,
    since: Annotated[str | None, Query()] = None,
    until: Annotated[str | None, Query()] = None,
    source: Annotated[str | None, Query()] = None,
    type: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
    format: Annotated[str, Query(pattern="^(geojson|csv)$")] = "geojson",
) -> dict:
    rows = query_events(
        session,
        bbox=bbox,
        since=_parse_dt(since),
        until=_parse_dt(until),
        sources=source.split(",") if source else None,
        types=type.split(",") if type else None,
        q=q,
        entity_id=None,
        limit=settings.EVENTS_MAX_LIMIT,
        offset=0,
    )
    write_audit(
        session,
        user.username,
        "events.export",
        {
            "format": format,
            "filters": {"bbox": bbox, "since": since, "until": until, "source": source, "type": type, "q": q},
            "count": len(rows),
        },
        request,
    )
    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["id", "source", "type", "observed_at", "lat", "lon", "title", "severity", "risk_score", "raw_ref"])
        for r in rows:
            writer.writerow([r.id, r.source, r.type, r.observed_at.isoformat(), r.lat, r.lon, r.title, r.severity, r.risk_score, r.raw_ref])
        return {"format": "csv", "content": buf.getvalue(), "count": len(rows)}
    return {"format": "geojson", **_collection(rows), "count": len(rows)}


@router.get("")
def list_events(
    session: SessionDep,
    settings: SettingsDep,
    user: CurrentUser,
    bbox: Annotated[str | None, Query()] = None,
    since: Annotated[str | None, Query()] = None,
    until: Annotated[str | None, Query()] = None,
    source: Annotated[str | None, Query()] = None,
    type: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
    entity_id: Annotated[int | None, Query()] = None,
    limit: Annotated[int, Query(ge=1)] = 0,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    limit = limit or settings.EVENTS_DEFAULT_LIMIT
    limit = min(limit, settings.EVENTS_MAX_LIMIT)
    rows = query_events(
        session,
        bbox=bbox,
        since=_parse_dt(since),
        until=_parse_dt(until),
        sources=source.split(",") if source else None,
        types=type.split(",") if type else None,
        q=q,
        entity_id=entity_id,
        limit=limit,
        offset=offset,
    )
    return _collection(rows)


@router.get("/{event_id}")
def get_event(event_id: int, session: SessionDep, user: CurrentUser) -> dict:
    row = session.get(Event, event_id)
    if row is None:
        raise HTTPException(status_code=404, detail="event not found")
    return _feature(row)
