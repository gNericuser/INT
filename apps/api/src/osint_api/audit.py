from __future__ import annotations

from typing import Any

from fastapi import Request
from osint_shared.models import AuditLog
from sqlalchemy.orm import Session


def write_audit(
    session: Session,
    user: str | None,
    action: str,
    detail: dict[str, Any] | None = None,
    request: Request | None = None,
) -> None:
    """Append an audit-log row and commit. Never let auditing break the request path."""
    try:
        session.add(
            AuditLog(
                user=user,
                action=action,
                detail=detail or {},
                ip=request.client.host if request is not None and request.client else None,
            )
        )
        session.commit()
    except Exception:
        session.rollback()
