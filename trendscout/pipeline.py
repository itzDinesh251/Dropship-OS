"""The four-stage pipeline as one callable — used by both the CLI (main.py)
and the web trigger (trendscout/web.py). Any trigger mechanism calls this
without modifying the core logic."""

from __future__ import annotations

import datetime

from .config import Config, get_config, pipeline_mode
from .sheets import build_writer
from .stage1_discover import feed_mode_of, stage1_discover_trends
from .stage2_score import stage2_score_and_dedupe
from .stage3_source import stage3_find_suppliers
from .stage4_review import stage4_write_to_review_sheet


def _overall_status(sources: list, candidate_count: int) -> str:
    if candidate_count > 0:
        return "ok"
    if any(s.get("status") in ("ok", "ok_empty") for s in sources):
        return "ok_empty"
    return "failed"


def _persist_run(cfg: Config, mode: str, limit_per_source, candidates: list | None, feed_mode: str | None = None) -> None:
    """Record the run in the discovery store. Best-effort — NEVER fails the run.

    Every completed run persists its run row AND its candidates — mock, demo,
    or live; test or full pipeline (2026-12 requirement: history browsing
    across runs)."""
    try:
        import time
        import uuid

        from . import discovery_store
        from .stage1_discover import LAST_SOURCE_STATUS
        from .redaction import redact_secrets

        sources = list(LAST_SOURCE_STATUS)
        count = len(candidates or [])
        run_id = f"run_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        store = discovery_store.get_store(cfg)
        store.save_run(
            {
                "id": run_id,
                "finished_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "mode": mode,
                "feed_mode": feed_mode or pipeline_mode(cfg),
                "status": _overall_status(sources, count),
                "limit_per_source": limit_per_source,
                "candidate_count": count,
                "sources": sources,
            }
        )
        if candidates:
            store.save_candidates(
                run_id, [discovery_store.candidate_row(run_id, c) for c in candidates]
            )
    except Exception as err:  # persistence is a feature, never a failure mode
        print(f"[discovery-store] persistence skipped: {redact_secrets(str(err))[:200]}")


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
    _persist_run(
        cfg,
        mode="live",
        limit_per_source=None,
        candidates=scored_data,
        feed_mode=feed_mode_of(cfg),
    )
    enriched_data = stage3_find_suppliers(scored_data, cfg)
    print(f"[stage3] suppliers attached: {sum(len(c['suppliers']) for c in enriched_data)}")
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    target = stage4_write_to_review_sheet(enriched_data, cfg, writer=writer, now_iso=now_iso)
    print(f"[stage4] review table: {target}")
    return target, writer.read_rows()


def run_discovery_test(
    cfg: Config | None = None, item_limit: int | None = None, force_mock: bool = False
) -> list:
    """Discovery-only TEST path: stage 1 (discovery) + stage 2 (scoring) ONLY.

    Deliberately skips stage 3 (supplier sourcing) and stage 4 (review-store
    writes); it can never trigger imports or syncs. Used by the dashboard's
    clearly labeled "Discovery-only test" button for judging discovery quality.
    item_limit caps results per source (the dashboard's items/source dropdown).
    force_mock (or USE_MOCK_DISCOVERY env) runs the local fixture with zero
    external calls. Every run records run + candidates for history browsing.
    """
    cfg = cfg or get_config()
    raw_data = stage1_discover_trends(cfg, item_limit=item_limit, force_mock=force_mock)
    print(f"[disc-test] stage1 discovery: {len(raw_data)} raw rows")
    scored_data = stage2_score_and_dedupe(raw_data, cfg)
    print(f"[disc-test] stage2 scored candidates: {len(scored_data)}")
    # Retain scoring-dropped rows as structured REJECTED candidates so no
    # source tab is ever silently empty: every discovered row stays visible
    # with a machine-readable reason (C-015: structured rejection reasons).
    kept_urls = {
        str(l.get("url") or "") for c in scored_data for l in (c.get("content_links") or [])
    } | {
        str(it.get("content_url") or "") for c in scored_data for it in (c.get("items") or [])
    }
    retained: list = []
    for r in raw_data:
        u = str(r.get("content_url") or "")
        if u and u not in kept_urls:
            name = r.get("product_name", "")
            retained.append(
                {
                    "product_name": name,
                    "title": name,
                    "source_key": r.get("source_key", ""),
                    "source_keys": [r.get("source_key", "")],
                    "platforms": r.get("platforms") or [r.get("source_platform", "")],
                    "keyword": r.get("keyword", ""),
                    "content_links": [{"platform": r.get("source_platform", ""), "url": u}],
                    "post_url": u,
                    "product_url": r.get("product_url", ""),
                    "thumbnail_image_url": r.get("thumbnail_image_url", ""),
                    "thumbnail_url": r.get("thumbnail_image_url", ""),
                    "engagement_metrics": r.get("engagement_metrics") or {},
                    "engagement": r.get("engagement_metrics") or {},
                    "scores": {},
                    "score_breakdown": {},
                    "score_total": "",
                    "row_status": "rejected",
                    "rejection_reasons": ["below_score_cutoff"],
                }
            )
    # Normalizer-rejected rows (A2 no_product_text, A4 stale_post, ...) are
    # ALSO retained as structured rejected cards: a filtered row must never
    # silently vanish (C-013 / KI-011).
    from .caption import clean_caption
    from .stage1_discover import LAST_REJECTED_ROWS

    for rr in list(LAST_REJECTED_ROWS):
        rawr = rr.get("raw") or {}
        name = ""
        for _f in ("product_name", "title", "productName", "desc", "caption",
                   "headline", "postTitle", "pageName", "text", "query"):
            _v = str(rawr.get(_f) or "").strip()
            if _v:
                name = _v
                break
        if not name and rawr.get("body"):
            name = str(rawr.get("body")).strip().splitlines()[0][:120]
        u = str(
            rawr.get("webVideoUrl") or rawr.get("url") or rawr.get("contentUrl")
            or rawr.get("permalink") or rawr.get("link") or rawr.get("postUrl") or ""
        )
        retained.append(
            {
                "product_name": name,
                "title": name,
                "display_name": clean_caption(name) or name,
                "raw_caption": name,
                "source_key": rr.get("source_key", ""),
                "source_keys": [rr.get("source_key", "")],
                "platforms": [rr.get("platform", "")],
                "keyword": str(rawr.get("keyword") or ""),
                "content_links": [{"platform": rr.get("platform", ""), "url": u}] if u else [],
                "post_url": u,
                "product_url": "",
                "thumbnail_image_url": "",
                "thumbnail_url": "",
                "engagement_metrics": {},
                "engagement": {},
                "scores": {},
                "score_breakdown": {},
                "score_total": "",
                "row_status": "rejected",
                "rejection_reasons": [rr.get("reason") or "unknown"],
            }
        )
    if retained:
        print(f"[disc-test] retained {len(retained)} rejected rows for review")
    scored_data = scored_data + retained
    _persist_run(
        cfg,
        mode="test",
        limit_per_source=item_limit,
        candidates=scored_data,
        feed_mode=feed_mode_of(cfg, force_mock),
    )
    return scored_data
