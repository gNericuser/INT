from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from osint_feed_sdk import registry
from osint_shared.models import FeedHealth, User
from sqlalchemy import select

from ..audit import write_audit
from ..deps import SessionDep, SettingsDep
from ..security import require_role

router = APIRouter(prefix="/api/feeds", tags=["feeds"])


def _serialize(cfg, health) -> dict:
    return {
        "name": cfg.name,
        "type": cfg.type,
        "enabled": cfg.enabled,
        "schedule_seconds": cfg.schedule_seconds,
        "url": cfg.url,
        "stream": cfg.stream,
        "rate_limit_rps": cfg.rate_limit_rps,
        "license": cfg.license,
        "health": health,
    }


@router.get("")
def list_feeds(session: SessionDep, user: Annotated[User, Depends(require_role("viewer"))]) -> list[dict]:
    health_rows = {h.source: h for h in session.execute(select(FeedHealth)).scalars().all()}
    out = []
    for cfg in registry.discover():
        h = health_rows.get(cfg.name)
        health = None
        if h:
            health = {
                "status": h.status,
                "last_run": h.last_run.isoformat() if h.last_run else None,
                "last_success": h.last_success.isoformat() if h.last_success else None,
                "last_error": h.last_error,
                "events_ingested": h.events_ingested,
            }
        out.append(_serialize(cfg, health))
    return out


@router.get("/{name}")
def feed_detail(name: str, session: SessionDep, user: Annotated[User, Depends(require_role("viewer"))]) -> dict:
    try:
        cfg = next(c for c in registry.discover() if c.name == name)
    except StopIteration:
        raise HTTPException(status_code=404, detail="feed not found")
    h = session.execute(select(FeedHealth).where(FeedHealth.source == name)).scalar_one_or_none()
    health = None
    if h:
        health = {
            "status": h.status,
            "last_run": h.last_run.isoformat() if h.last_run else None,
            "last_success": h.last_success.isoformat() if h.last_success else None,
            "last_error": h.last_error,
            "events_ingested": h.events_ingested,
        }
    return _serialize(cfg, health)


@router.post("/{name}/run")
async def run_feed(
    name: str,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    user: Annotated[User, Depends(require_role("analyst"))],
) -> dict:
    """Trigger an immediate ingestion run of one feed (scheduled runs happen in the worker)."""
    names = [c.name for c in registry.discover()]
    if name not in names:
        raise HTTPException(status_code=404, detail="feed not found")
    factory = request.app.state.session_factory

    def _run() -> dict:
        from osint_pipeline import ingest_feed_by_name

        return ingest_feed_by_name(name, factory, settings)

    stats = await run_in_threadpool(_run)
    write_audit(session, user.username, "feed.run", {"feed": name, "stats": stats}, request)
    return stats
