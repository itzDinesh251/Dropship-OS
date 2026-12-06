"""TrendDiscoveryPipeline: gather → normalize → rank → persist.

Each source runs concurrently and fails independently: a source that errors
logs a warning and contributes nothing rather than aborting the run.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable, Sequence

from .models import RawSignal, Trend, utcnow
from .normalize import normalize_signal
from .score import score_trend
from .sources.base import BaseSource
from .storage import TrendStore


class TrendDiscoveryPipeline:
    def __init__(
        self,
        sources: Sequence[BaseSource],
        store: TrendStore,
        *,
        logger: logging.Logger | None = None,
        concurrency: int = 6,
    ) -> None:
        self.sources = list(sources)
        self.store = store
        self.log = logger or logging.getLogger("trend_discovery")
        self.concurrency = max(1, concurrency)

    # -- stages ---------------------------------------------------------------

    async def gather(self) -> list[RawSignal]:
        """Run every source concurrently; failures are logged, not raised."""
        semaphore = asyncio.Semaphore(self.concurrency)

        async def run_source(source: BaseSource) -> list[RawSignal]:
            async with semaphore:
                try:
                    signals = await source.gather()
                    self.log.info("source %s returned %d signals", source.name, len(signals))
                    return signals
                except Exception as exc:  # noqa: BLE001 - one bad source must not kill the run
                    self.log.warning("source %s failed, continuing without it: %s", source.name, exc)
                    return []

        results = await asyncio.gather(*(run_source(s) for s in self.sources))
        signals: list[RawSignal] = []
        for batch in results:
            signals.extend(batch)
        self.log.info("gathered %d raw signals from %d sources", len(signals), len(self.sources))
        return signals

    @staticmethod
    def normalize(signals: Iterable[RawSignal]) -> list[Trend]:
        """Coerce to the unified schema and collapse within-run duplicates."""
        best: dict[tuple[str, str, str], Trend] = {}
        for raw in signals:
            trend = normalize_signal(raw)
            if trend is None:
                continue
            key = (trend.keyword, trend.platform, trend.day)
            existing = best.get(key)
            if existing is None:
                best[key] = trend
            else:
                # merge duplicate observations of the same trend in one run
                best[key] = Trend(
                    keyword=existing.keyword,
                    platform=existing.platform,
                    category=existing.category,
                    volume_estimate=max(existing.volume_estimate, trend.volume_estimate),
                    growth_rate=max(existing.growth_rate, trend.growth_rate),
                    competition=min(existing.competition, trend.competition),
                    timestamp=max(existing.timestamp, trend.timestamp),
                    metadata=trend.metadata,
                    score=existing.score,
                )
        return list(best.values())

    @staticmethod
    def rank(trends: Iterable[Trend]) -> list[Trend]:
        """Score each trend and sort best-first."""
        scored = [t.with_score(score_trend(t.growth_rate, t.volume_estimate, t.competition)) for t in trends]
        scored.sort(key=lambda t: (-t.score, -t.volume_estimate, t.keyword))
        return scored

    async def persist(self, trends: Sequence[Trend]) -> int:
        return await self.store.persist(trends)

    # -- entry point ----------------------------------------------------------

    async def run(self) -> list[Trend]:
        raw = await self.gather()
        normalized = self.normalize(raw)
        ranked = self.rank(normalized)
        inserted = await self.persist(ranked)
        self.log.info(
            "pipeline done at %s: %d raw -> %d unique trends (%d new rows)",
            utcnow().isoformat(),
            len(raw),
            len(ranked),
            inserted,
        )
        return ranked
