from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = "postgresql+psycopg2://osint:osint@localhost:5432/osint"
    REDIS_URL: str = "redis://localhost:6379/0"
    BROKER: str = "redis"  # "redis" or "memory" (memory only works single-process)

    JWT_SECRET: str = "dev-insecure-secret-change-me"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    OSINT_ADMIN_PASSWORD: str = ""  # seeds the initial admin user if the users table is empty

    AUTO_CREATE_DB: bool = True  # dev convenience; use migrations in production
    RETENTION_DAYS: int = 90

    CORS_ORIGINS: list[str] = ["http://localhost:5173"]

    EVENTS_DEFAULT_LIMIT: int = 1000
    EVENTS_MAX_LIMIT: int = 5000

    USER_AGENT: str = "osint-platform/1.0 (contact: admin@example.com)"
    FEEDS_DIR: str = "feeds"  # relative to working directory unless absolute

    # Event bus channels
    CHANNEL_EVENTS: str = "osint:events"
    CHANNEL_NOTIFICATIONS: str = "osint:notifications"


@lru_cache
def get_settings() -> Settings:
    return Settings()
