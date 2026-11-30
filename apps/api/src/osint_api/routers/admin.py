from __future__ import annotations

import secrets
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from osint_shared.models import Alert, AuditLog, Entity, Event, FeedHealth, Notification, User
from osint_shared.models import ApiKey as ApiKeyModel
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ..audit import write_audit
from ..deps import SessionDep, SettingsDep
from ..security import ROLE_RANK, api_key_hash, hash_password, require_role

router = APIRouter(prefix="/api/admin", tags=["admin"])

AdminUser = Annotated[User, Depends(require_role("admin"))]


class CreateUserRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=8, max_length=256)
    role: str = Field(default="viewer")

    def validate_role(self) -> None:
        if self.role not in ROLE_RANK:
            raise ValueError(f"role must be one of {sorted(ROLE_RANK)}")


class CreateApiKeyRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    role: str = Field(default="viewer")


@router.get("/stats")
def stats(session: SessionDep, user: AdminUser) -> dict:
    def count(model) -> int:
        return session.execute(select(func.count(model.id))).scalar_one()

    return {
        "events": count(Event),
        "entities": count(Entity),
        "alerts": count(Alert),
        "notifications": count(Notification),
        "users": count(User),
        "feeds_reporting": session.execute(select(func.count(FeedHealth.source))).scalar_one(),
    }


@router.get("/users")
def list_users(session: SessionDep, user: AdminUser) -> list[dict]:
    rows = session.execute(select(User).order_by(User.created_at)).scalars().all()
    return [
        {"id": u.id, "username": u.username, "role": u.role, "disabled": u.disabled, "created_at": u.created_at.isoformat()}
        for u in rows
    ]


@router.post("/users", status_code=201)
def create_user(body: CreateUserRequest, request: Request, session: SessionDep, admin: AdminUser) -> dict:
    body.validate_role()
    exists = session.execute(select(User).where(User.username == body.username)).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=409, detail="username already exists")
    user = User(username=body.username, password_hash=hash_password(body.password), role=body.role)
    session.add(user)
    session.commit()
    session.refresh(user)
    write_audit(session, admin.username, "user.create", {"username": user.username, "role": user.role}, request)
    return {"id": user.id, "username": user.username, "role": user.role}


@router.post("/users/{user_id}/disable", status_code=204)
def disable_user(user_id: int, request: Request, session: SessionDep, admin: AdminUser) -> None:
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="user not found")
    user.disabled = True
    session.commit()
    write_audit(session, admin.username, "user.disable", {"user_id": user_id}, request)


@router.post("/api-keys", status_code=201)
def create_api_key(body: CreateApiKeyRequest, request: Request, session: SessionDep, admin: AdminUser) -> dict:
    if body.role not in ROLE_RANK:
        raise HTTPException(status_code=422, detail=f"role must be one of {sorted(ROLE_RANK)}")
    raw_key = secrets.token_urlsafe(32)
    session.add(ApiKeyModel(name=body.name, key_hash=api_key_hash(raw_key), role=body.role, user_id=admin.id))
    session.commit()
    write_audit(session, admin.username, "api_key.create", {"name": body.name, "role": body.role}, request)
    return {"api_key": raw_key, "name": body.name, "role": body.role}


@router.get("/audit")
def audit_log(session: SessionDep, admin: AdminUser, limit: int = 200) -> list[dict]:
    rows = session.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 1000))).scalars().all()
    return [
        {
            "id": r.id,
            "user": r.user,
            "action": r.action,
            "detail": r.detail,
            "ip": r.ip,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/cleanup")
def run_cleanup(request: Request, session: SessionDep, settings: SettingsDep, admin: AdminUser) -> dict:
    from osint_pipeline.ingest import cleanup_retention

    factory = request.app.state.session_factory
    result = cleanup_retention(factory, settings.RETENTION_DAYS)
    result["at"] = datetime.now(timezone.utc).isoformat()
    write_audit(session, admin.username, "retention.cleanup", result, request)
    return result
