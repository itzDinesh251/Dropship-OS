"""Redact secret env values from any string headed for logs or API responses.

Nothing TrendScout prints, logs, or returns may contain a configured secret.
Every env var whose NAME looks credential-like (TOKEN/KEY/SECRET/PASSWORD/
WEBHOOK/CREDENTIAL/SERVICE_ACCOUNT) has its VALUE — and, for URLs, its path
and query fragments too (requests errors split host from path) — replaced
with "[redacted]". Short values (< 6 chars) are skipped so ordinary output
is never mangled.
"""

from __future__ import annotations

import os
import re
from urllib.parse import urlparse

_SENSITIVE_NAME_RE = re.compile(
    r"(TOKEN|KEY|SECRET|PASSWORD|WEBHOOK|CREDENTIAL|SERVICE_ACCOUNT)", re.I
)
_MIN_LEN = 6


def _secret_fragments() -> list[str]:
    frags: set[str] = set()
    for name, val in os.environ.items():
        if not val or len(val) < _MIN_LEN:
            continue
        if name != "APP_PASSWORD" and not _SENSITIVE_NAME_RE.search(name):
            continue
        frags.add(val)
        if "://" in val:
            u = urlparse(val)
            for part in (u.path, u.query):
                if part and len(part) >= _MIN_LEN:
                    frags.add(part)
    return sorted(frags, key=len, reverse=True)


def redact_secrets(text: str) -> str:
    out = text or ""
    for frag in _secret_fragments():
        out = out.replace(frag, "[redacted]")
    return out
