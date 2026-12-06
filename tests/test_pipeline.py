"""End-to-end pipeline tests with stub sources (no network access needed)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import aiohttp

from trend_discovery.models import RawSignal
from trend_discovery.pipeline import TrendDiscoveryPipeline
from trend_discovery.rate_limit import RateLimiter
from trend_discovery.sources.base import BaseSource
from trend_discovery.storage import TrendStore

WHEN = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)


def signal(keyword: str, *, platform: str = "stub", volume: int = 100_000,
           growth: float = 1.0, competition: float = 0.3) -> RawSignal:
    return RawSignal(
        keyword=keyword,
        platform=platform,
        category="test",
        volume_estimate=volume,
        growth_rate=growth,
        competition=competition,
        timestamp=WHEN,
    )


class StubSource(BaseSource):
    name = "stub"
    platform = "stub"

    def __init__(self, signals: list[RawSignal], *, fail: bool = False,
                 platform_name: str | None = None, **kwargs) -> None:
        kwargs.setdefault("rate_limiter", RateLimiter(0.0, 0.0))
        kwargs.setdefault("retry_base_delay", 0.0)
        super().__init__(**kwargs)
        self._signals = signals
        self._fail = fail
        if platform_name:
            self.platform = platform_name

    async def _gather(self) -> list[RawSignal]:
        if self._fail:
            raise RuntimeError("boom")
        return list(self._signals)


class FlakySource(StubSource):
    """Fails transiently `failures` times, then succeeds — exercises retry."""

    def __init__(self, signals: list[RawSignal], failures: int = 1, **kwargs) -> None:
        super().__init__(signals, **kwargs)
        self.failures = failures
        self.calls = 0

    async def _gather(self) -> list[RawSignal]:
        self.calls += 1
        if self.calls <= self.failures:
            raise aiohttp.ClientConnectionError("transient")
        return list(self._signals)


def run_pipeline(sources, db_path):
    async def run():
        store = await TrendStore(db_path).open()
        try:
            pipeline = TrendDiscoveryPipeline(sources, store)
            return await pipeline.run(), await store.fetch_top()
        finally:
            await store.close()
    return asyncio.run(run())


def test_pipeline_end_to_end_rank_and_persist(tmp_path) -> None:
    sources = [
        StubSource([signal("led sunset lamp", growth=2.0), signal("neck fan", growth=0.1)]),
        StubSource(
            [signal("led sunset lamp", volume=10_000)],  # duplicate keyword+platform+day
            platform_name="stub",
        ),
    ]
    ranked, rows = run_pipeline(sources, tmp_path / "t.db")

    # duplicate collapsed during normalization (3 raw signals -> 2 trends)
    assert [t.keyword for t in ranked] == ["led sunset lamp", "neck fan"]
    # ranked best-first by score
    assert ranked[0].score > ranked[1].score
    assert ranked[0].score > 0
    # persisted without duplicates
    assert len(rows) == 2
    lamp = next(r for r in rows if r["keyword"] == "led sunset lamp")
    assert lamp["times_seen"] == 1  # one run = one observation
    assert lamp["volume_estimate"] == 100_000  # max wins on merge


def test_rerun_same_day_does_not_duplicate(tmp_path) -> None:
    db = tmp_path / "t.db"
    sources = [StubSource([signal("viral ice roller")])]
    _, rows_first = run_pipeline(sources, db)
    _, rows_second = run_pipeline(sources, db)
    assert len(rows_first) == 1
    assert len(rows_second) == 1
    assert rows_second[0]["times_seen"] == 2


def test_failing_source_is_isolated(tmp_path) -> None:
    sources = [
        StubSource([signal("good signal")], fail=True),
        StubSource([signal("kept signal")]),
    ]
    ranked, rows = run_pipeline(sources, tmp_path / "t.db")
    assert [t.keyword for t in ranked] == ["kept signal"]
    assert len(rows) == 1


def test_retry_recovers_from_transient_failure(tmp_path) -> None:
    source = FlakySource([signal("flaky keyword")], failures=1)

    async def run():
        return await source.gather()

    signals = asyncio.run(run())
    assert [s.keyword for s in signals] == ["flaky keyword"]
    assert source.calls == 2  # first attempt failed, second succeeded


def test_retry_exhaustion_returns_empty(tmp_path) -> None:
    source = FlakySource([signal("never")], failures=10, retries=2)

    async def run():
        return await source.gather()

    assert asyncio.run(run()) == []
    assert source.calls == 3  # 1 + 2 retries
