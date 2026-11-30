"""Manual operations CLI.

    python -m osint_worker.cli list
    python -m osint_worker.cli ingest usgs_earthquakes
    python -m osint_worker.cli ingest --all
    python -m osint_worker.cli cleanup
"""

from __future__ import annotations

import argparse
import json

import osint_shared.models  # noqa: F401  (registers tables on Base.metadata)
from osint_feed_sdk import registry
from osint_shared.config import get_settings
from osint_shared.db import Base, create_engine_for, session_factory_for


def main() -> None:
    parser = argparse.ArgumentParser(prog="osint_worker.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    ing = sub.add_parser("ingest")
    ing.add_argument("feed", nargs="?")
    ing.add_argument("--all", action="store_true")
    sub.add_parser("cleanup")
    args = parser.parse_args()

    settings = get_settings()
    engine = create_engine_for(settings.DATABASE_URL)
    if settings.AUTO_CREATE_DB:
        Base.metadata.create_all(engine)
    factory = session_factory_for(engine)

    if args.command == "list":
        for cfg in registry.discover():
            print(f"{cfg.name:24s} type={cfg.type:16s} enabled={cfg.enabled} every={cfg.schedule_seconds}s")
        return
    if args.command == "ingest":
        from osint_pipeline import ingest_feed_by_name

        names = [c.name for c in registry.discover()] if args.all else [args.feed]
        if not names or (not args.all and not args.feed):
            parser.error("ingest requires a feed name or --all")
        for name in names:
            print(json.dumps(ingest_feed_by_name(name, factory, settings)))
        return
    if args.command == "cleanup":
        from osint_pipeline.ingest import cleanup_retention

        print(json.dumps(cleanup_retention(factory, settings.RETENTION_DAYS)))


if __name__ == "__main__":
    main()
