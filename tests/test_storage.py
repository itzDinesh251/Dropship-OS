"""Tests for SQLite persistence and deduplication."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from trend_discovery.models import Trend
from trend_discovery.storage import TrendStore

DAY_ONE = datetime(2026, 12, 6, 9, 0, tzinfo=timezone.utc)
DAY_TWO = DAY_ONE + timedelta(days=1)


def make_trend(
    keyword: str = "led sunset lamp",
    platform: str = "tiktok",
    *,
    volume: int = 100_000,
    growth: float = 1.0,
    competition: float = 0.3,
    score: float = 0.5,
    when: datetime = DAY_ONE,
) -> Trend:
    return Trend(
        keyword=keyword,
        platform=platform,
        category="general",
        volume_estimate=volume,
        growth_rate=growth,
        competition=competition,
        timestamp=when,
        metadata={"k": 1},
        score=score,
    )


def test_persist_inserts_new_row(tmp_path) -> None:
    store = TrendStore(tmp_path / "trends.db")

    async def run() -> int:
        await store.open()
        try:
            inserted = await store.persist([make_trend()])
            return inserted
        finally:
            await store.close()

    assert asyncio.run(run()) == 1
    assert asyncio.run(_count(tmp_path / "trends.db")) == 1


def test_duplicate_same_day_is_merged_not_duplicated(tmp_path) -> None:
    db = tmp_path / "trends.db"

    async def run() -> tuple[int, int, list[dict]]:
        store = await TrendStore(db).open()
        try:
            first = await store.persist([make_trend(volume=100_000, score=0.5)])
            second = await store.persist([make_trend(volume=250_000, score=0.7)])
            rows = await store.fetch_top()
            return first, second, rows
        finally:
            await store.close()

    first, second, rows = asyncio.run(run())
    assert first == 1
    assert second == 0  # no new row
    assert len(rows) == 1
    assert rows[0]["times_seen"] == 2
    # best values win on merge
    assert rows[0]["volume_estimate"] == 250_000
    assert rows[0]["score"] == 0.7


def test_same_trend_different_day_is_new_history(tmp_path) -> None:
    db = tmp_path / "trends.db"

    async def run() -> int:
        store = await TrendStore(db).open()
        try:
            await store.persist([make_trend(when=DAY_ONE)])
            await store.persist([make_trend(when=DAY_TWO)])
            return await store.count()
        finally:
            await store.close()

    assert asyncio.run(run()) == 2


def test_different_platforms_are_distinct(tmp_path) -> None:
    db = tmp_path / "trends.db"

    async def run() -> int:
        store = await TrendStore(db).open()
        try:
            await store.persist(
                [make_trend(platform="tiktok"), make_trend(platform="pinterest")]
            )
            return await store.count()
        finally:
            await store.close()

    assert asyncio.run(run()) == 2


def test_fetch_top_orders_by_score_and_respects_min(tmp_path) -> None:
    db = tmp_path / "trends.db"

    async def run() -> list[str]:
        store = await TrendStore(db).open()
        try:
            await store.persist(
                [
                    make_trend(keyword="low", score=0.2),
                    make_trend(keyword="high", score=0.9),
                    make_trend(keyword="mid", score=0.6),
                ]
            )
            rows = await store.fetch_top(limit=10, min_score=0.5)
            return [row["keyword"] for row in rows]
        finally:
            await store.close()

    assert asyncio.run(run()) == ["high", "mid"]


async def _count(db_path) -> int:
    store = await TrendStore(db_path).open()
    try:
        return await store.count()
    finally:
        await store.close()
