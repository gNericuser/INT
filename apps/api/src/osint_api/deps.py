from __future__ import annotations

from typing import Annotated, Iterator

from fastapi import Depends, Request
from osint_shared.config import Settings
from sqlalchemy.orm import Session, sessionmaker


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_session(request: Request) -> Iterator[Session]:
    factory: sessionmaker[Session] = request.app.state.session_factory
    session = factory()
    try:
        yield session
    finally:
        session.close()


SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[Session, Depends(get_session)]
