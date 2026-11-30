"""User-managed known locations (POIs). These are fused onto the map alongside
feed data under source="known_locations"."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from osint_shared.events import NormalizedEvent
from osint_shared.models import Event, User
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..audit import write_audit
from ..deps import SessionDep, SettingsDep
from ..security import CurrentUser, require_role

router = APIRouter(prefix="/api/poi", tags=["poi"])


class PoiIn(BaseModel):
    name: str = Field(min_length=1, max_length=256)
    lon: float = Field(ge=-180, le=180)
    lat: float = Field(ge=-90, le=90)
    kind: str = Field(default="poi", max_length=64)
    description: str | None = None
    properties: dict = Field(default_factory=dict)


@router.get("")
def list_pois(session: SessionDep, user: CurrentUser, limit: int = 1000) -> dict:
    rows = session.execute(
        select(Event).where(Event.source == "known_locations").order_by(Event.created_at.desc()).limit(min(limit, 5000))
    ).scalars().all()
    from .events import _collection

    return _collection(rows)


@router.post("", status_code=201)
def create_poi(
    body: PoiIn,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    user: Annotated[User, Depends(require_role("analyst"))],
) -> dict:
    ev = NormalizedEvent(
        source="known_locations",
        type="poi",
        observed_at=datetime.now(timezone.utc),
        geometry={"type": "Point", "coordinates": [body.lon, body.lat]},
        title=body.name,
        description=body.description,
        properties={"kind": body.kind, "poi_id": body.name.lower().replace(" ", "-"), **body.properties},
        entity_kind="poi",
        entity_key=body.name.lower().replace(" ", "-"),
        confidence=1.0,
        license="user-provided",
    )
    from osint_pipeline import process_events

    stats = process_events([ev], request.app.state.session_factory, settings)
    write_audit(
        session,
        user.username,
        "poi.create",
        {"name": body.name, "lon": body.lon, "lat": body.lat, "stored": stats.stored},
        request,
    )
    row = session.execute(select(Event).where(Event.source == "known_locations").order_by(Event.id.desc())).scalars().first()
    from .events import _feature

    return _feature(row)


@router.delete("/{poi_id}", status_code=204)
def delete_poi(poi_id: int, request: Request, session: SessionDep, user: Annotated[User, Depends(require_role("analyst"))]) -> None:
    row = session.execute(select(Event).where(Event.id == poi_id, Event.source == "known_locations")).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="poi not found")
    session.delete(row)
    session.commit()
    write_audit(session, user.username, "poi.delete", {"id": poi_id}, request)
