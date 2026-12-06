"""Data models for the trend discovery pipeline.

`RawSignal` is what each source emits. `normalize_signal` converts it to a
`Trend` that follows the unified schema shared by every source:

    {keyword, platform, category, volume_estimate, growth_rate,
     competition, timestamp, metadata}
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any, Mapping

UNIFIED_SCHEMA_FIELDS = (
    "keyword",
    "platform",
    "category",
    "volume_estimate",
    "growth_rate",
    "competition",
    "timestamp",
    "metadata",
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class RawSignal:
    """A loosely-typed signal straight from a source, before normalization."""

    keyword: str
    platform: str
    category: str = "general"
    volume_estimate: int = 0
    growth_rate: float = 0.0
    competition: float = 0.5
    timestamp: datetime | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Trend:
    """A normalized, validated trend signal."""

    keyword: str
    platform: str
    category: str
    volume_estimate: int
    growth_rate: float
    competition: float
    timestamp: datetime
    metadata: Mapping[str, Any] = field(default_factory=dict)
    score: float = 0.0

    def with_score(self, score: float) -> "Trend":
        return replace(self, score=score)

    @property
    def day(self) -> str:
        """UTC calendar day of the signal — the dedup bucket."""
        return self.timestamp.astimezone(timezone.utc).date().isoformat()

    def to_dict(self) -> dict[str, Any]:
        return {
            "keyword": self.keyword,
            "platform": self.platform,
            "category": self.category,
            "volume_estimate": self.volume_estimate,
            "growth_rate": self.growth_rate,
            "competition": self.competition,
            "timestamp": self.timestamp.astimezone(timezone.utc).isoformat(),
            "metadata": dict(self.metadata),
            "score": self.score,
        }
