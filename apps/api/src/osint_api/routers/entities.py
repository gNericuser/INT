from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from osint_shared.models import Entity, Event, User
from sqlalchemy import select

from ..deps import SessionDep
from ..security import CurrentUser, require_role
from .events import _collection

router = APIRouter(prefix="/api/entities", tags=["entities"])


@router.get("")
def list_entities(session: SessionDep, user: Annotated[User, Depends(require_role("viewer"))], limit: int = 200) -> list[dict]:
    rows = session.execute(select(Entity).order_by(Entity.event_count.desc()).limit(min(limit, 1000))).scalars().all()
    return [
        {
            "id": e.id,
            "kind": e.kind,
            "entity_key": e.entity_key,
            "name": e.name,
            "identifiers": e.identifiers,
            "first_seen": e.first_seen.isoformat(),
            "last_seen": e.last_seen.isoformat(),
            "event_count": e.event_count,
        }
        for e in rows
    ]


@router.get("/{entity_id}/events")
def entity_events(entity_id: int, session: SessionDep, user: CurrentUser, limit: int = 500) -> dict:
    entity = session.get(Entity, entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail="entity not found")
    rows = session.execute(
        select(Event).where(Event.entity_id == entity_id).order_by(Event.observed_at.desc()).limit(min(limit, 5000))
    ).scalars().all()
    return _collection(rows)
