"""The four-stage pipeline as one callable — used by both the CLI (main.py)
and the web trigger (trendscout/web.py). Any trigger mechanism calls this
without modifying the core logic."""

from __future__ import annotations

import datetime

from .config import Config, get_config
from .sheets import build_writer
from .stage1_discover import stage1_discover_trends
from .stage2_score import stage2_score_and_dedupe
from .stage3_source import stage3_find_suppliers
from .stage4_review import stage4_write_to_review_sheet


def run_pipeline(cfg: Config | None = None, writer=None, dry_run: bool = False) -> tuple[str, list]:
    """Run discovery -> scoring -> sourcing -> review sheet.

    Returns (review_table_location, rows).
    """
    cfg = cfg or get_config()
    writer = writer or build_writer(cfg, dry_run=dry_run)
    raw_data = stage1_discover_trends(cfg)
    print(f"[stage1] discovery: {len(raw_data)} raw rows")
    scored_data = stage2_score_and_dedupe(raw_data, cfg)
    print(f"[stage2] scored candidates: {len(scored_data)}")
    enriched_data = stage3_find_suppliers(scored_data, cfg)
    print(f"[stage3] suppliers attached: {sum(len(c['suppliers']) for c in enriched_data)}")
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    target = stage4_write_to_review_sheet(enriched_data, cfg, writer=writer, now_iso=now_iso)
    print(f"[stage4] review table: {target}")
    return target, writer.read_rows()


def run_discovery_test(cfg: Config | None = None, item_limit: int | None = None) -> list:
    """Discovery-only TEST path: stage 1 (discovery) + stage 2 (scoring) ONLY.

    Deliberately skips stage 3 (supplier sourcing) and stage 4 (review-store
    writes); it can never trigger imports or syncs. Used by the dashboard's
    clearly labeled "Discovery-only test" button for judging discovery quality.
    item_limit caps results per source (the dashboard's items/source dropdown).
    """
    cfg = cfg or get_config()
    raw_data = stage1_discover_trends(cfg, item_limit=item_limit)
    print(f"[disc-test] stage1 discovery: {len(raw_data)} raw rows")
    scored_data = stage2_score_and_dedupe(raw_data, cfg)
    print(f"[disc-test] stage2 scored candidates: {len(scored_data)}")
    return scored_data
