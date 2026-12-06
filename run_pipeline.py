#!/usr/bin/env python3
"""Example: run the trend discovery pipeline and print the top trends.

    python3 run_pipeline.py --limit 15 --db data/trends.db --export trends.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging

import aiofiles

from trend_discovery import RateLimiter, TrendDiscoveryPipeline, TrendStore
from trend_discovery.sources import default_sources

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
)
log = logging.getLogger("run_pipeline")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the trend discovery pipeline")
    parser.add_argument("--db", default="data/trends.db", help="SQLite database path")
    parser.add_argument("--limit", type=int, default=10, help="rows to print")
    parser.add_argument("--min-score", type=float, default=0.0, help="score cutoff")
    parser.add_argument("--export", default=None, help="optional JSON export path")
    return parser


async def main() -> None:
    args = build_parser().parse_args()

    store = await TrendStore(args.db).open()
    try:
        sources = default_sources(
            rate_limiter=RateLimiter(1.0, 2.0),
            logger=log,
        )
        pipeline = TrendDiscoveryPipeline(sources, store, logger=log)

        trends = await pipeline.run()

        print(f"\n{'SCORE':>6}  {'PLATFORM':<12} {'GROWTH':>7} {'VOLUME':>10}  KEYWORD")
        print("-" * 90)
        for trend in trends[: args.limit]:
            print(
                f"{trend.score:6.3f}  {trend.platform:<12} "
                f"{trend.growth_rate:7.2f} {trend.volume_estimate:10,d}  "
                f"{trend.keyword[:48]}"
            )

        rows = await store.fetch_top(limit=args.limit, min_score=args.min_score)
        log.info("database holds %d deduplicated trends", await store.count())

        if args.export:
            async with aiofiles.open(args.export, "w", encoding="utf-8") as fh:
                await fh.write(json.dumps(rows, indent=2, default=str))
            log.info("exported %d rows to %s", len(rows), args.export)
    finally:
        await store.close()


if __name__ == "__main__":
    asyncio.run(main())
