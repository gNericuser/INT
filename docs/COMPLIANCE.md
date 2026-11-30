# Ethics & compliance guardrails

This platform is for legitimate OSINT work: threat intelligence, journalism,
research, disaster monitoring, infrastructure analysis. The guardrails below are
enforced in code, not just documented.

## What the platform does

- **Public and aggregated data only.** Feeds ingest public APIs, open datasets and
  user-provided locations. There is no capability for scraping private individuals,
  no social-graph crawling, no facial recognition, no device-level tracking.
- **robots.txt respected per host** (`respect_robots: true` in feed.yaml) and every
  feed has a configurable per-host rate limit. A single honest User-Agent
  (`USER_AGENT` in .env) identifies the platform to data sources.
- **PII redaction at ingestion.** `osint_shared/pii.py` strips emails, phone numbers,
  SSN-like and card-like strings from all free text and redacts sensitive property
  keys (`phone`, `email`, `ssn`, `api_key`, …) before anything is stored or shown.
- **Provenance on every event.** Source URL, license and fetch timestamp are stored
  and shown in the UI, so every point on the map can be traced and attributed.
- **Access control.** JWT or API-key auth, RBAC (viewer / analyst / admin), and an
  audit log of logins, exports, feed runs, user management and alert changes.
- **Retention & deletion.** `RETENTION_DAYS` (default 90) drives automatic cleanup
  (`osint.cleanup` beat task, or `POST /api/admin/cleanup`). Deleting a source's
  events removes the data; there is no shadow copy in the pipeline.
- **Takedown.** If a data subject or source asks for removal, an admin can delete
  the affected events (by source/time via cleanup, or individually by id) — the
  audit log records it.

## What you must not do with it

- Do not use it to locate, profile, harass or dox private individuals.
- Do not point feeds at authenticated/private content or bypass access controls.
- Respect each source's terms of service and license; keep attribution intact.
- If you operate it for an organization, add your responsible-disclosure and
  data-handling policy on top of this baseline.
