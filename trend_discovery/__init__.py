"""Trend Discovery Pipeline.

An AI-assisted trend discovery pipeline for a dropshipping agent: pulls
trending/viral signals from six sources, normalizes them into one schema,
scores them (growth × 0.4 + volume × 0.3 + (1 − competition) × 0.3) and
persists them to SQLite with deduplication.

    from trend_discovery import TrendDiscoveryPipeline, TrendStore
    from trend_discovery.sources import default_sources

    store = await TrendStore("data/trends.db").open()
    pipeline = TrendDiscoveryPipeline(default_sources(), store)
    top = await pipeline.run()
"""
from __future__ import annotations

from .models import UNIFIED_SCHEMA_FIELDS, RawSignal, Trend
from .normalize import normalize_keyword, normalize_signal
from .pipeline import TrendDiscoveryPipeline
from .rate_limit import RateLimiter
from .retry import with_retries
from .score import score_trend
from .storage import TrendStore

__version__ = "1.0.0"

__all__ = [
    "UNIFIED_SCHEMA_FIELDS",
    "RawSignal",
    "Trend",
    "normalize_keyword",
    "normalize_signal",
    "TrendDiscoveryPipeline",
    "RateLimiter",
    "with_retries",
    "score_trend",
    "TrendStore",
    "__version__",
]
