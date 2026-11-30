PY ?= python3

.PHONY: install test lint up down logs run-feed web-dev web-build portable

portable:
	$(PY) scripts/portable.py

install:
	$(PY) -m pip install -e packages/shared -e packages/feed_sdk -e packages/pipeline -e apps/api -e apps/worker
	$(PY) -m pip install pytest httpx

test:
	$(PY) -m pytest -q

lint:
	$(PY) -m ruff check . || true

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=100

run-feed:
	$(PY) -m osint_worker.cli ingest $(FEED)

web-dev:
	cd web && npm run dev

web-build:
	cd web && npm run build
