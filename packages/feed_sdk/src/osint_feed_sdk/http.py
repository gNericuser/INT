"""HTTP client used by all feeds.

Compliance-first by design:
- per-host token-bucket rate limiting (feeds declare rate_limit_rps)
- robots.txt is fetched and respected per host unless a feed explicitly opts out
- a configurable, honest User-Agent is sent on every request
- bounded retries with backoff on 429/5xx
"""

from __future__ import annotations

import threading
import time
import urllib.robotparser
from typing import Any
from urllib.parse import urlparse

import httpx
from osint_shared.config import Settings


class RobotsDisallowed(RuntimeError):
    def __init__(self, url: str) -> None:
        super().__init__(f"robots.txt disallows fetching {url}")
        self.url = url


class HttpClient:
    def __init__(
        self,
        settings: Settings,
        *,
        default_rps: float = 0.5,
        respect_robots: bool = True,
        timeout: float = 30.0,
        max_retries: int = 3,
    ) -> None:
        self._settings = settings
        self._default_rps = default_rps
        self._respect_robots = respect_robots
        self._timeout = timeout
        self._max_retries = max_retries
        self._client = httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": settings.USER_AGENT, "Accept": "application/json, text/*, */*"},
        )
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self._robots_lock = threading.Lock()
        self._last_request: dict[str, float] = {}
        self._rate_lock = threading.Lock()

    def _robots_for(self, url: str) -> urllib.robotparser.RobotFileParser | None:
        if not self._respect_robots:
            return None
        host = urlparse(url).netloc
        with self._robots_lock:
            rp = self._robots.get(host)
        if rp is None:
            rp = urllib.robotparser.RobotFileParser()
            scheme = urlparse(url).scheme or "https"
            robots_url = f"{scheme}://{host}/robots.txt"
            try:
                resp = self._client.get(robots_url, timeout=10.0, follow_redirects=True)
                if resp.status_code == 200:
                    rp.parse(resp.text.splitlines())
                else:
                    rp.allow_all = True  # no robots.txt -> treat as allowed
            except Exception:
                rp.allow_all = True  # robots.txt unreachable -> treat as allowed
            with self._robots_lock:
                self._robots[host] = rp
        return rp

    def _throttle(self, url: str, rps: float) -> None:
        host = urlparse(url).netloc
        min_interval = 1.0 / max(rps, 0.01)
        with self._rate_lock:
            now = time.monotonic()
            wait = min_interval - (now - self._last_request.get(host, 0.0))
            if wait > 0:
                time.sleep(wait)
            self._last_request[host] = time.monotonic()

    def get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        auth: tuple[str, str] | None = None,
        rps: float | None = None,
        respect_robots: bool | None = None,
    ) -> httpx.Response:
        robots_on = self._respect_robots if respect_robots is None else respect_robots
        if robots_on:
            rp = self._robots_for(url)
            if rp is not None and not rp.can_fetch(self._settings.USER_AGENT, url):
                raise RobotsDisallowed(url)
        self._throttle(url, rps if rps is not None else self._default_rps)
        last_exc: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                resp = self._client.get(url, params=params, headers=headers, auth=auth)
            except httpx.TransportError as exc:
                last_exc = exc
                time.sleep(0.5 * (attempt + 1))
                continue
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < self._max_retries - 1:
                time.sleep(1.0 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp
        raise RuntimeError(f"GET {url} failed after {self._max_retries} attempts: {last_exc}")

    def close(self) -> None:
        self._client.close()
