#!/usr/bin/env python3
"""TrendScout — on-demand product-research pipeline (pure code, no middleware).

    python main.py                 # run discovery -> scoring -> sourcing -> review sheet
    python main.py --dry-run       # run but print/CSV only (no Google Sheet write)
    python main.py --demo          # force the demo catalog (no APIFY_TOKEN needed)
    python main.py sync-approvals  # import rows marked "Approved" in the review sheet

The pipeline is four plain functions chained together. Any trigger mechanism —
this CLI, the web "Run Research" button (trendscout/web.py), a cron job later,
a workflow tool later — calls the same run_pipeline() without modifying the
core logic:

    0 6 * * *  cd /path/to/Dropship-OS && .venv/bin/python main.py   # future cron
"""

from __future__ import annotations

import argparse
import os

from trendscout.config import get_config, pipeline_mode
from trendscout.pipeline import run_pipeline
from trendscout.sheets import build_writer
from trendscout.stage4_review import sync_approvals


def main() -> None:
    parser = argparse.ArgumentParser(description="TrendScout pipeline (on-demand)")
    parser.add_argument("command", nargs="?", default="run", choices=["run", "sync-approvals"])
    parser.add_argument("--demo", action="store_true", help="force the demo catalog")
    parser.add_argument("--dry-run", action="store_true", help="write CSV locally, print summary")
    args = parser.parse_args()

    if args.demo:
        os.environ.pop("APIFY_TOKEN", None)  # pipeline_mode() -> demo

    cfg = get_config()
    if args.command == "sync-approvals":
        results = sync_approvals(cfg)
        if not results:
            print("No approved-but-unimported rows found.")
        return

    writer = build_writer(cfg, dry_run=args.dry_run)
    run_pipeline(cfg, writer=writer, dry_run=args.dry_run)
    print(f"mode: {pipeline_mode(cfg)}{' (dry-run)' if args.dry_run else ''}")


if __name__ == "__main__":
    main()
