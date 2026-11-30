"""Portable single-process runner — no Docker, Postgres or Redis required.

Runs the API (FastAPI/uvicorn), the feed scheduler and the built web UI in one
process, using SQLite and the in-memory event bus (so SSE live updates work).

    python scripts/portable.py            # then open http://127.0.0.1:8000
    cd web && npm install && npm run build   # once, to build the UI (web/dist)

Env overrides: DATABASE_URL, OSINT_ADMIN_PASSWORD, JWT_SECRET, OSINT_FEEDS_DIR.
Streaming feeds (AIS) are skipped in portable mode — they need the full stack.
"""

from __future__ import annotations

import os
import secrets
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for pkg in ["packages/shared/src", "packages/feed_sdk/src", "packages/pipeline/src", "apps/api/src"]:
    sys.path.insert(0, str(ROOT / pkg))

os.environ["DATABASE_URL"] = os.environ.get("DATABASE_URL", f"sqlite:///{ROOT / 'osint-portable.db'}")
os.environ["BROKER"] = "memory"
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("AUTO_CREATE_DB", "true")
os.environ.setdefault("OSINT_FEEDS_DIR", str(ROOT / "feeds"))
os.environ.setdefault("CORS_ORIGINS", '["*"]')
if not os.environ.get("JWT_SECRET") or os.environ["JWT_SECRET"].startswith("dev-"):
    os.environ["JWT_SECRET"] = secrets.token_hex(32)
admin_password = os.environ.get("OSINT_ADMIN_PASSWORD") or secrets.token_urlsafe(12)
os.environ["OSINT_ADMIN_PASSWORD"] = admin_password

from fastapi.staticfiles import StaticFiles  # noqa: E402
from osint_api.main import create_app  # noqa: E402
from osint_feed_sdk import registry  # noqa: E402
from osint_pipeline import ingest_feed_by_name  # noqa: E402
from osint_shared.config import get_settings  # noqa: E402


def scheduler_loop(settings, factory) -> None:
    feeds = [c for c in registry.discover() if c.enabled and not c.stream]
    if not feeds:
        print("[portable] no enabled poll feeds found", flush=True)
    next_run = {c.name: 0.0 for c in feeds}
    while True:
        now = time.time()
        for cfg in feeds:
            if now >= next_run[cfg.name]:
                next_run[cfg.name] = now + cfg.schedule_seconds
                try:
                    stats = ingest_feed_by_name(cfg.name, factory, settings)
                    print(
                        f"[feed] {cfg.name}: {stats.get('status')} stored={stats.get('stored')} "
                        f"dup={stats.get('duplicates')} err={stats.get('error', '')}",
                        flush=True,
                    )
                except Exception as exc:
                    print(f"[feed] {cfg.name} ERROR: {exc}", flush=True)
        time.sleep(5)


def main() -> None:
    import uvicorn

    settings = get_settings()
    app = create_app(settings)
    dist = ROOT / "web" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="web")
    else:
        print("[portable] web/dist not found — build the UI once with: cd web && npm install && npm run build", flush=True)
    threading.Thread(target=scheduler_loop, args=(settings, app.state.session_factory), daemon=True).start()
    print(f"[portable] UI + API: http://127.0.0.1:8000   login: admin / {admin_password}", flush=True)
    print("[portable] Ctrl+C to stop", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")


if __name__ == "__main__":
    main()
