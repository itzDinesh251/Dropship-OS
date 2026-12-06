"""Normalization: raw source signals → the unified `Trend` schema.

Every source has its own vocabulary (hashtags, queries, product titles, video
titles) and its own idea of volume/growth. This module is the single funnel
that makes them comparable:

* keywords are lowercased, de-hashtagged, whitespace-collapsed
* volume is coerced to a non-negative int
* growth is coerced to float (may be negative)
* competition is clamped to [0, 1]
* timestamps are forced to timezone-aware UTC
* signals with an empty keyword are dropped (returns ``None``)
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from .models import RawSignal, Trend, utcnow

_WHITESPACE = re.compile(r"\s+")


def normalize_keyword(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip().lower()
    text = text.lstrip("#")
    text = _WHITESPACE.sub(" ", text)
    return text.strip()


def _coerce_int(value: Any, default: int = 0) -> int:
    try:
        return max(0, int(round(float(value))))
    except (TypeError, ValueError):
        return default


def _coerce_float(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    if result != result:  # NaN
        return default
    return result


def _coerce_timestamp(value: Any) -> datetime:
    if isinstance(value, datetime):
        ts = value
    else:
        ts = utcnow()
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def normalize_signal(raw: RawSignal) -> Trend | None:
    """Validate/coerce a RawSignal into a Trend. None if unusable."""
    keyword = normalize_keyword(raw.keyword)
    if not keyword:
        return None

    competition = min(1.0, max(0.0, _coerce_float(raw.competition, 0.5)))

    return Trend(
        keyword=keyword,
        platform=str(raw.platform or "unknown").strip().lower() or "unknown",
        category=normalize_keyword(raw.category) or "general",
        volume_estimate=_coerce_int(raw.volume_estimate),
        growth_rate=_coerce_float(raw.growth_rate),
        competition=competition,
        timestamp=_coerce_timestamp(raw.timestamp),
        metadata=dict(raw.metadata or {}),
    )
