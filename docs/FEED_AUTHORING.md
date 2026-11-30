# Adding a new feed

Feeds are plugins. No core code changes are needed.

## 1. Create the directory

```
feeds/my_source/
├── feed.yaml                 # declarative config
├── feed.py                   # parser (class Feed)
└── tests/fixtures/sample.*   # recorded sample for the contract test
```

## 2. feed.yaml

```yaml
name: my_source            # unique id (used as event.source)
type: news                 # normalized event type shown on the map
enabled: true
schedule_seconds: 300      # how often the worker polls it
url: https://example.org/api/data.json
rate_limit_rps: 0.5        # per-host rate limit (be a good citizen)
respect_robots: true       # robots.txt is checked per host before fetching
license: CC BY 4.0         # stored on every event for attribution
# auth_env: MY_API_TOKEN   # optional: env var with a bearer token
# stream: true             # for websocket-style sources (see aisstream_vessels)
# options:                 # free-form, feed-specific settings
#   key: value
```

## 3. feed.py

```python
from osint_feed_sdk import Feed
from osint_shared.events import NormalizedEvent

class Feed(Feed):
    def fetch(self, client):            # client is rate-limited + robots-aware httpx wrapper
        return client.get(self.config.url, rps=self.config.rate_limit_rps).json()

    def parse(self, raw):               # raw -> Iterable[NormalizedEvent]
        for item in raw["items"]:
            yield NormalizedEvent(
                source=self.config.name,
                type=self.config.type,
                observed_at=...,
                geometry={"type": "Point", "coordinates": [lon, lat]},
                title=item["title"],
                properties={...},
                external_id=item["id"],     # enables exact dedupe
                raw_ref=item["url"],        # provenance link
                license=self.config.license,
                entity_kind="vessel",       # optional entity linking
                entity_key=item["mmsi"],
            )
```

Every event goes through the pipeline automatically: PII redaction → dedupe →
severity/risk scoring → storage → entity linking → geofence alert evaluation →
live publish to the map.

## 4. Contract test

Add `tests/feeds` coverage in `tests/test_feeds.py` (or a local test) that loads
the fixture and asserts the parsed fields. CI runs these so upstream API changes
fail loudly.

## 5. Run it

The beat schedule is rebuilt from `feed.yaml` automatically:

```
python -m osint_worker.cli ingest my_source     # one-off
make run-feed FEED=my_source
```
