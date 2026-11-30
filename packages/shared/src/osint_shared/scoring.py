"""Deterministic severity / risk scoring per event type."""

from __future__ import annotations

from typing import Any

from .events import NormalizedEvent

SEVERITIES = ("low", "medium", "high", "critical")

_WEATHER_SEVERITY = {
    "extreme": ("critical", 95.0),
    "severe": ("high", 75.0),
    "moderate": ("medium", 50.0),
    "minor": ("low", 20.0),
    "unknown": ("low", 10.0),
}


def _earthquake(props: dict[str, Any]) -> tuple[str, float]:
    try:
        mag = float(props.get("mag") or 0.0)
    except (TypeError, ValueError):
        mag = 0.0
    if mag >= 7.0:
        return ("critical", min(100.0, mag * 13.0))
    if mag >= 6.0:
        return ("high", min(100.0, mag * 13.0))
    if mag >= 4.5:
        return ("medium", min(100.0, mag * 12.0))
    return ("low", min(100.0, mag * 10.0))


def assess(event: NormalizedEvent) -> tuple[str, float]:
    """Return (severity, risk_score 0-100) for an event. Feeds may override by
    setting severity/risk_score explicitly; assess() fills in defaults."""
    if event.severity and event.risk_score is not None:
        return (event.severity, event.risk_score)
    t, p = event.type, event.properties
    if t == "earthquake":
        sev, risk = _earthquake(p)
    elif t == "wildfire":
        conf = str(p.get("confidence", "")).lower()
        sev, risk = ("medium", 45.0) if conf in ("high", "nominal") else ("low", 15.0)
    elif t == "weather_alert":
        sev, risk = _WEATHER_SEVERITY.get(str(p.get("severity", "")).lower(), ("low", 10.0))
    elif t == "threat_intel":
        try:
            score = float(p.get("score") or 50.0)
        except (TypeError, ValueError):
            score = 50.0
        if score >= 90:
            sev, risk = "critical", score
        elif score >= 70:
            sev, risk = "high", score
        elif score >= 40:
            sev, risk = "medium", score
        else:
            sev, risk = "low", score
    elif t == "news":
        sev, risk = "low", 20.0
    else:
        sev, risk = "low", 10.0
    return (sev, round(risk, 1))
