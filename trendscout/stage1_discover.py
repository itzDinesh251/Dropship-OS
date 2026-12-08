"""Stage 1 — Discovery. Scheduled scraping of trend sources via direct Apify
actor calls (TikTok Shop daily; Meta Ads, Pinterest, Trends/Amazon, Reddit
weekly), mapped into the unified Raw_Trend_Feed schema:

    {product_name, source_platform, content_url, engagement_metrics,
     thumbnail_image_url, date_scraped}

Live mode never mixes synthetic rows into the feed — a failed source just
reports the error and the other sources carry the run. Demo mode (no
APIFY_TOKEN) serves the deterministic seed catalog instead.
"""

from __future__ import annotations

import json
import os

from .redaction import redact_secrets
import time

from .apify import as_num, as_str, run_actor
from .config import Config, get_config, pipeline_mode
from .demo_data import demo_trend_signals, generate_demo_raw_items, next_demo_run_idx

# Trend signals from the most recent stage-1 run (read by stage 2).
LAST_SIGNALS: list = []

# Per-source outcome of the most recent stage-1 run (read by the Discovery-only
# test panel: raw/kept counts, redacted errors, first-item key names).
LAST_SOURCE_STATUS: list = []

# Source registry: key -> (label, platform, actor input builder)
# Actor IDs live in config.actors (env-overridable). Inputs follow each
# actor's documented schema (verified against the Apify Store, 2026-12):
#   tiktok    clockworks~tiktok-scraper        searchQueries/searchSection/resultsPerPage
#   meta-ads  apify~facebook-ads-scraper       startUrls (Ad Library search URL)/resultsLimit
#   pinterest memo23~pinterest-search-scraper  searchQueries/searchScope/maxItems
#   trends    axiomworks~google-trends-scraper searchTerms/outputs/maxItems
#   reddit    apify~reddit-scraper             startUrls (subreddit top URLs)/includeMediaLinks/maxItems
SOURCES = [
    (
        "tiktok",
        "TikTok Shop / Creative Center",
        "TikTok",
        {
            "searchQueries": ["tiktok made me buy it"],
            "searchSection": "/video",
            "resultsPerPage": 20,
        },
    ),
    (
        "meta-ads",
        "Instagram + Facebook Ads",
        "IG / FB Ads",
        {
            "startUrls": [
                {
                    "url": "https://www.facebook.com/ads/library/?active_status=active"
                    "&ad_type=all&country=ALL&q=dropshipping&search_type=keyword_unordered"
                }
            ],
            "resultsLimit": 20,
        },
    ),
    (
        "pinterest",
        "Pinterest Trends",
        "Pinterest",
        {"searchQueries": ["trending products"], "searchScope": "pins", "maxItems": 20},
    ),
    (
        "trends",
        "Amazon Movers & Shakers + Google Trends",
        "Amazon / Google Trends",
        {
            "searchTerms": ["trending products", "tiktok made me buy it"],
            "outputs": ["relatedQueries", "relatedTopics"],
            "maxItems": 20,
        },
    ),
    (
        "reddit",
        "Reddit niche subreddits",
        "Reddit",
        {
            "startUrls": [
                {"url": "https://www.reddit.com/r/shutupandtakemymoney/top/?t=week"},
                {"url": "https://www.reddit.com/r/CoolGadgets/top/?t=week"},
            ],
            "includeMediaLinks": True,
            "maxItems": 20,
        },
    ),
]


def _normalize_row(r: dict, platform: str, source_key: str) -> dict | None:
    name = as_str(
        r.get("product_name")
        or r.get("title")
        or r.get("productName")
        or r.get("desc")
        or r.get("caption")
        or r.get("headline")
        or r.get("postTitle")
        or r.get("pageName")
        or r.get("text")
        or r.get("query")
    )
    url = as_str(
        r.get("content_url")
        or r.get("url")
        or r.get("link")
        or r.get("video_url")
        or r.get("productUrl")
        or r.get("webVideoUrl")
        or r.get("shareUrl")
        or r.get("postUrl")
        or r.get("permalink")
        or r.get("postLink")
        or r.get("adLinkUrl")
        or r.get("adSnapshotUrl")
        or r.get("linkUrl")
        or r.get("landingPageUrl")
        or r.get("sourceUrl")
    )
    if not name or not url:
        return None
    now = time.time()
    return {
        "id": as_str(r.get("id") or f"{source_key}:{url}"),
        "product_name": name,
        "source_platform": platform,
        "source_key": source_key,
        "content_url": url,
        "engagement_metrics": {
            "views": as_num(r.get("views") or r.get("playCount") or r.get("videoPlayCount")),
            "likes": as_num(
                r.get("likes") or r.get("diggCount") or r.get("upVotes") or r.get("ups")
                or r.get("saves") or r.get("reactions")
            ),
            "comments": as_num(
                r.get("comments") or r.get("commentCount") or r.get("numberOfComments")
                or r.get("commentsCount")
            ),
            "shares": as_num(
                r.get("shares") or r.get("shareCount") or r.get("repin_count") or r.get("repins")
            ),
            "sold_count": as_num(
                r.get("soldCount") or r.get("sold") or r.get("sales")
                or r.get("itemsSold") or r.get("totalSold") or r.get("salesVolume")
            ),
        },
        "thumbnail_image_url": as_str(r.get("thumbnail_image_url") or r.get("thumbnailUrl") or r.get("imageUrl") or r.get("cover")),
        "seller_info": as_str(r.get("seller_info") or r.get("authorName") or r.get("author")),
        "keyword": as_str(r.get("keyword")),
        "date_scraped": now,
        "date_first_seen": now,
        "image_hash": None,
        "baseline_engagement_score": None,
    }


def _load_baselines(data_dir: str) -> dict:
    path = os.path.join(data_dir, "baselines.json")
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_baselines(data_dir: str, baselines: dict) -> None:
    os.makedirs(data_dir, exist_ok=True)
    with open(os.path.join(data_dir, "baselines.json"), "w") as f:
        json.dump(baselines, f)


# Per-source item-count fields, capped when a lightweight test limit is set.
_LIMIT_KEYS = ("resultsPerPage", "resultsLimit", "maxItems", "productsPerSearch")


def _limited_input(run_input: dict, item_limit: int | None) -> dict:
    """Cap each source's item-count field for lightweight test pulls.

    With item_limit=None the configured input is returned unchanged (the
    normal Run Research path)."""
    out = dict(run_input)
    if not item_limit:
        return out
    for key in _LIMIT_KEYS:
        if key in out:
            try:
                out[key] = max(1, min(int(out[key]), int(item_limit)))
            except (TypeError, ValueError):
                out[key] = int(item_limit)
    return out


def stage1_discover_trends(cfg: Config | None = None, item_limit: int | None = None) -> list:
    """Return Raw_Trend_Feed rows. Plain function — any trigger can call it.

    item_limit caps results per source (used by the Discovery-only test's
    dropdown); None keeps the configured per-source limits (Run Research)."""
    cfg = cfg or get_config()
    mode = pipeline_mode(cfg)
    raw: list = []
    signals: list = []

    if mode == "demo":
        run_idx = next_demo_run_idx(cfg.data_dir)
        raw = generate_demo_raw_items(run_idx)
        if item_limit:
            raw = raw[: max(1, int(item_limit))]
        signals = demo_trend_signals()
        status_rows = [
            {
                "key": "demo",
                "label": "Demo catalog (synthetic)",
                "platform": "DEMO",
                "actor": "—",
                "input": {},
                "raw": len(raw),
                "kept": len(raw),
                "sample_keys": [],
                "error": "",
            }
        ]
    else:
        status_rows = []
        for key, label, platform, run_input in SOURCES:
            actor = cfg.actors.get(key)
            effective_input = _limited_input(run_input, item_limit)
            entry = {
                "key": key,
                "label": label,
                "platform": platform,
                "actor": actor or "—",
                "input": effective_input,
                "raw": 0,
                "kept": 0,
                "sample_keys": [],
                "error": "",
            }
            if not actor:
                entry["error"] = "no actor configured"
                status_rows.append(entry)
                continue
            try:
                items = run_actor(cfg.apify_token, actor, effective_input)
                entry["raw"] = len(items)
                if items:
                    first = items[0] if isinstance(items[0], dict) else {}
                    entry["sample_keys"] = sorted(str(k) for k in first.keys())[:16]
                for r in items:
                    row = _normalize_row(r, platform, key)
                    if row:
                        raw.append(row)
                        entry["kept"] += 1
            except Exception as err:
                # NEVER mix synthetic rows into a live feed — record and move on.
                entry["error"] = redact_secrets(str(err))[:300]
                print(f"[stage1] {key}: {entry['error']}")
            status_rows.append(entry)
    global LAST_SOURCE_STATUS
    LAST_SOURCE_STATUS = status_rows

    # Growth baselines: first-seen engagement snapshot per row (persisted so
    # later runs measure delta-against-baseline, not volume).
    baselines = _load_baselines(cfg.data_dir)
    for row in raw:
        rid = row["id"]
        if row.get("baseline_engagement_score") is not None:
            continue
        if rid not in baselines:
            from .scoring import engagement_score

            baselines[rid] = round(engagement_score(row["engagement_metrics"]))
        row["baseline_engagement_score"] = baselines[rid]
    if raw:
        _save_baselines(cfg.data_dir, baselines)

    # Signals are attached for stage 2 (demo supplies them; live trend-signal
    # keywords come from the rows themselves).
    if not signals:
        seen = {}
        for row in raw:
            k = (row.get("keyword") or "").strip()
            if k and k not in seen:
                seen[k] = {"keyword": k, "momentum": 0}
        signals = list(seen.values())
    global LAST_SIGNALS
    LAST_SIGNALS = signals  # read by stage 2
    return raw
