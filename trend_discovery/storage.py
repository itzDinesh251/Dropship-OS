"""SQLite persistence with deduplication.

Dedup key is (keyword, platform, trend_day) where `trend_day` is the UTC
calendar day of the signal timestamp — i.e. keyword + platform + timestamp
bucketed to the day. Re-running the pipeline on the same day updates the
existing row (max volume/growth/score, min competition, times_seen += 1)
instead of inserting a duplicate, while day-over-day history is preserved.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .models import Trend, utcnow

SCHEMA = """
CREATE TABLE IF NOT EXISTS trends (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    keyword           TEXT    NOT NULL,
    platform          TEXT    NOT NULL,
    category          TEXT    NOT NULL DEFAULT 'general',
    volume_estimate   INTEGER NOT NULL DEFAULT 0,
    growth_rate       REAL    NOT NULL DEFAULT 0.0,
    competition       REAL    NOT NULL DEFAULT 0.5,
    score             REAL    NOT NULL DEFAULT 0.0,
    timestamp         TEXT    NOT NULL,
    trend_day         TEXT    NOT NULL,
    metadata          TEXT    NOT NULL DEFAULT '{}',
    first_seen        TEXT    NOT NULL,
    last_seen         TEXT    NOT NULL,
    times_seen        INTEGER NOT NULL DEFAULT 1,
    UNIQUE (keyword, platform, trend_day)
);
CREATE INDEX IF NOT EXISTS idx_trends_score ON trends (score DESC);
"""

UPSERT_SQL = """
INSERT INTO trends (
    keyword, platform, category, volume_estimate, growth_rate, competition,
    score, timestamp, trend_day, metadata, first_seen, last_seen, times_seen
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
ON CONFLICT (keyword, platform, trend_day) DO UPDATE SET
    volume_estimate = MAX(excluded.volume_estimate, trends.volume_estimate),
    growth_rate     = MAX(excluded.growth_rate, trends.growth_rate),
    competition     = MIN(excluded.competition, trends.competition),
    score           = MAX(excluded.score, trends.score),
    timestamp       = excluded.timestamp,
    metadata        = excluded.metadata,
    last_seen       = excluded.last_seen,
    times_seen      = trends.times_seen + 1
"""


class TrendStore:
    """Async facade over a SQLite database file."""

    def __init__(self, db_path: str | Path = "data/trends.db") -> None:
        self.db_path = Path(db_path)
        self._conn: sqlite3.Connection | None = None
        self._lock = asyncio.Lock()

    # -- connection lifecycle -------------------------------------------------

    async def open(self) -> "TrendStore":
        async with self._lock:
            await asyncio.to_thread(self._open_sync)
        return self

    def _open_sync(self) -> None:
        if self._conn is not None:
            return
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.executescript(SCHEMA)
        conn.commit()
        self._conn = conn

    async def close(self) -> None:
        async with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def _require_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            raise RuntimeError("TrendStore is not open — call await store.open() first")
        return self._conn

    # -- writes ---------------------------------------------------------------

    async def persist(self, trends: Sequence[Trend]) -> int:
        """Upsert trends; returns how many were brand-new rows."""
        if not trends:
            return 0
        async with self._lock:
            return await asyncio.to_thread(self._persist_sync, list(trends))

    def _persist_sync(self, trends: list[Trend]) -> int:
        conn = self._require_conn()
        now_iso = utcnow().isoformat()
        inserted = 0
        for trend in trends:
            exists = conn.execute(
                "SELECT 1 FROM trends WHERE keyword = ? AND platform = ? AND trend_day = ?",
                (trend.keyword, trend.platform, trend.day),
            ).fetchone()
            conn.execute(
                UPSERT_SQL,
                (
                    trend.keyword,
                    trend.platform,
                    trend.category,
                    trend.volume_estimate,
                    trend.growth_rate,
                    trend.competition,
                    trend.score,
                    trend.timestamp.isoformat(),
                    trend.day,
                    json.dumps(dict(trend.metadata), default=str),
                    now_iso,
                    now_iso,
                ),
            )
            if exists is None:
                inserted += 1
        conn.commit()
        return inserted

    # -- reads ----------------------------------------------------------------

    async def fetch_top(self, limit: int = 20, min_score: float = 0.0) -> list[dict[str, Any]]:
        async with self._lock:
            return await asyncio.to_thread(self._fetch_top_sync, limit, min_score)

    def _fetch_top_sync(self, limit: int, min_score: float) -> list[dict[str, Any]]:
        conn = self._require_conn()
        rows = conn.execute(
            """
            SELECT * FROM trends
            WHERE score >= ?
            ORDER BY score DESC, volume_estimate DESC
            LIMIT ?
            """,
            (float(min_score), int(limit)),
        ).fetchall()
        return [dict(row) for row in rows]

    async def count(self) -> int:
        async with self._lock:
            conn = self._require_conn()
            return int(conn.execute("SELECT COUNT(*) FROM trends").fetchone()[0])
