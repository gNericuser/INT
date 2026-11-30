from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from osint_shared.models import Alert, Notification, User
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..deps import SessionDep
from ..security import CurrentUser, require_role

router = APIRouter(prefix="/api", tags=["alerts"])


class AlertIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    geometry: dict  # GeoJSON polygon the alert watches
    keywords: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    types: list[str] = Field(default_factory=list)


def _alert_out(a: Alert) -> dict:
    return {
        "id": a.id,
        "name": a.name,
        "geometry": a.geometry,
        "keywords": a.keywords,
        "sources": a.sources,
        "types": a.types,
        "active": a.active,
        "created_at": a.created_at.isoformat(),
    }


@router.get("/alerts")
def list_alerts(session: SessionDep, user: CurrentUser) -> list[dict]:
    rows = session.execute(select(Alert).where(Alert.user_id == user.id)).scalars().all()
    return [_alert_out(a) for a in rows]


@router.post("/alerts", status_code=201)
def create_alert(body: AlertIn, session: SessionDep, user: Annotated[User, Depends(require_role("analyst"))]) -> dict:
    if body.geometry.get("type") not in ("Polygon", "MultiPolygon"):
        raise HTTPException(status_code=422, detail="geometry must be a GeoJSON Polygon or MultiPolygon")
    alert = Alert(
        user_id=user.id,
        name=body.name,
        geometry=body.geometry,
        keywords=[k.lower() for k in body.keywords],
        sources=body.sources,
        types=body.types,
    )
    session.add(alert)
    session.commit()
    session.refresh(alert)
    return _alert_out(alert)


@router.delete("/alerts/{alert_id}", status_code=204)
def delete_alert(alert_id: int, session: SessionDep, user: Annotated[User, Depends(require_role("analyst"))]) -> None:
    alert = session.execute(select(Alert).where(Alert.id == alert_id, Alert.user_id == user.id)).scalar_one_or_none()
    if alert is None:
        raise HTTPException(status_code=404, detail="alert not found")
    session.delete(alert)
    session.commit()


@router.get("/notifications")
def list_notifications(session: SessionDep, user: CurrentUser, unread_only: bool = False) -> list[dict]:
    stmt = select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(200)
    if unread_only:
        stmt = (
            select(Notification)
            .where(Notification.user_id == user.id, Notification.read.is_(False))
            .order_by(Notification.created_at.desc())
        )
    rows = session.execute(stmt).scalars().all()
    return [
        {
            "id": n.id,
            "alert_id": n.alert_id,
            "event_id": n.event_id,
            "read": n.read,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.post("/notifications/{notification_id}/read", status_code=204)
def mark_read(notification_id: int, session: SessionDep, user: CurrentUser) -> None:
    n = session.execute(
        select(Notification).where(Notification.id == notification_id, Notification.user_id == user.id)
    ).scalar_one_or_none()
    if n is None:
        raise HTTPException(status_code=404, detail="notification not found")
    n.read = True
    session.commit()
