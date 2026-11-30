"""Password hashing (stdlib PBKDF2), JWT issuing, and RBAC dependencies."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException, Query, Request, status
from osint_shared.config import Settings
from osint_shared.models import ApiKey, User
from sqlalchemy import select
from sqlalchemy.orm import Session

from .deps import get_session, get_settings

PBKDF2_ITERATIONS = 200_000
ROLE_RANK = {"viewer": 1, "analyst": 2, "admin": 3}


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _algo, iterations, salt, expected = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iterations))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(dk.hex(), expected)


def create_access_token(settings: Settings, user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.username,
        "role": user.role,
        "iat": now,
        "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def api_key_hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def get_current_user(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
    x_api_key: Annotated[str | None, Header()] = None,
    token: Annotated[str | None, Query()] = None,  # for EventSource/SSE, which cannot set headers
) -> User:
    if x_api_key:
        row = session.execute(select(ApiKey).where(ApiKey.key_hash == api_key_hash(x_api_key))).scalar_one_or_none()
        if row is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid API key")
        row.last_used_at = datetime.now(timezone.utc)
        if row.user_id is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="API key not bound to a user")
        user = session.get(User, row.user_id)
        if user is None or user.disabled:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="user disabled or missing")
        return user
    if authorization and authorization.startswith("Bearer "):
        raw_token = authorization[7:]
    elif token:
        raw_token = token
    else:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="missing credentials")
    try:
        payload = jwt.decode(raw_token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid or expired token")
    user = session.execute(select(User).where(User.username == payload.get("sub"))).scalar_one_or_none()
    if user is None or user.disabled:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="user disabled or missing")
    return user


def require_role(*roles: str):
    """Dependency factory: user's role must be at least as privileged as the highest given role."""
    needed = max(ROLE_RANK.get(r, 99) for r in roles)

    def dep(user: Annotated[User, Depends(get_current_user)]) -> User:
        if ROLE_RANK.get(user.role, 0) < needed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"requires role >= {roles[-1]}")
        return user

    return dep


CurrentUser = Annotated[User, Depends(get_current_user)]
