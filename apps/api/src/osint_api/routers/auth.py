from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from osint_shared.models import User
from pydantic import BaseModel
from sqlalchemy import select

from ..audit import write_audit
from ..deps import SessionDep, SettingsDep
from ..security import CurrentUser, create_access_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(body: LoginRequest, request: Request, session: SessionDep, settings: SettingsDep) -> dict:
    user = session.execute(select(User).where(User.username == body.username)).scalar_one_or_none()
    ok = user is not None and not user.disabled and verify_password(body.password, user.password_hash)
    write_audit(
        session,
        user.username if ok else None,
        "login.success" if ok else "login.failure",
        {"username": body.username},
        request,
    )
    if not ok:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid credentials")
    return {
        "access_token": create_access_token(settings, user),
        "token_type": "bearer",
        "username": user.username,
        "role": user.role,
    }


@router.get("/me")
def me(user: CurrentUser) -> dict:
    return {"username": user.username, "role": user.role}
