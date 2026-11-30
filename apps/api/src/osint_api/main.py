from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from osint_shared.config import Settings, get_settings
from osint_shared.db import Base, create_engine_for, session_factory_for
from osint_shared.models import User
from sqlalchemy import func, select

from .routers import all_routers
from .security import hash_password


def seed_admin(factory, settings: Settings) -> None:
    """Seed an initial admin user when the users table is empty and a password is configured."""
    if not settings.OSINT_ADMIN_PASSWORD:
        return
    with factory() as session:
        count = session.execute(select(func.count(User.id))).scalar_one()
        if count == 0:
            session.add(User(username="admin", password_hash=hash_password(settings.OSINT_ADMIN_PASSWORD), role="admin"))
            session.commit()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="OSINT Fusion Platform", version="1.0.0")
    app.state.settings = settings
    engine = create_engine_for(settings.DATABASE_URL)
    app.state.engine = engine
    app.state.session_factory = session_factory_for(engine)
    if settings.AUTO_CREATE_DB:
        Base.metadata.create_all(engine)
    seed_admin(app.state.session_factory, settings)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for router in all_routers:
        app.include_router(router)
    return app


app = create_app()
