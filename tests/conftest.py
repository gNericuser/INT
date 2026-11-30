import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

os.environ.setdefault("OSINT_FEEDS_DIR", str(ROOT / "feeds"))
os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")
os.environ.setdefault("BROKER", "memory")
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("OSINT_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AUTO_CREATE_DB", "true")

for pkg in ["packages/shared/src", "packages/feed_sdk/src", "packages/pipeline/src", "apps/api/src", "apps/worker/src"]:
    sys.path.insert(0, str(ROOT / pkg))

import pytest
from osint_shared.config import Settings
from osint_shared.db import Base, create_engine_for, session_factory_for


@pytest.fixture()
def settings(tmp_path) -> Settings:
    return Settings(
        DATABASE_URL=f"sqlite:///{tmp_path}/test.db",
        BROKER="memory",
        REDIS_URL="",
        JWT_SECRET="test-secret",
        OSINT_ADMIN_PASSWORD="test-admin-password",
        AUTO_CREATE_DB=True,
    )


@pytest.fixture()
def db_factory(settings):
    engine = create_engine_for(settings.DATABASE_URL)
    Base.metadata.create_all(engine)
    return session_factory_for(engine)


@pytest.fixture()
def feeds_dir() -> Path:
    return ROOT / "feeds"
