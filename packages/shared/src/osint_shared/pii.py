"""PII redaction applied to every event before it is stored or displayed.

The platform ingests public/aggregated data only. This module is a safety net
that strips anything that looks like personal data from free text and from
well-known sensitive property keys, so a misbehaving feed cannot leak PII
onto the map or into exports.
"""

from __future__ import annotations

import re
from typing import Any

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
CARD_RE = re.compile(r"\b(?:\d[ -]?){13,16}\b")
PHONE_RE = re.compile(r"(?<!\d)(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?|\d{2,4}[\s.-])\d{3,4}[\s.-]\d{4}(?!\d)")

PII_KEY_RE = re.compile(
    r"(ssn|social.?security|phone|mobile|tel\b|email|e.?mail|dob|date.?of.?birth|"
    r"passport|password|passwd|api.?key|apikey|token|secret|credit.?card|card.?number|iban|"
    r"home.?address|street.?address)",
    re.IGNORECASE,
)

MAX_DEPTH = 6


def redact_text(text: str) -> str:
    text = EMAIL_RE.sub("[REDACTED:email]", text)
    text = SSN_RE.sub("[REDACTED:ssn]", text)
    text = CARD_RE.sub("[REDACTED:card]", text)
    text = PHONE_RE.sub("[REDACTED:phone]", text)
    return text


def redact_properties(obj: Any, depth: int = 0) -> Any:
    if depth > MAX_DEPTH:
        return "[REDACTED]"
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for key, value in obj.items():
            if PII_KEY_RE.search(str(key)):
                out[key] = "[REDACTED]"
            else:
                out[key] = redact_properties(value, depth + 1)
        return out
    if isinstance(obj, (list, tuple)):
        return [redact_properties(v, depth + 1) for v in obj]
    if isinstance(obj, str):
        return redact_text(obj)
    return obj
