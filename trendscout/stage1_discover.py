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
                # Detail fetch per ad so rows carry the creative `snapshot`
                # (ad copy, images, video previews, destination link) instead
                # of bare list-view metadata. Verified flag name, 2026-12.
                "isDetailsPerAd": True,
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


_FB_AD_LIBRARY_URL = "https://www.facebook.com/ads/library/?id="


def _fb_body_text(snap: dict) -> str:
    """Ad copy from the creative snapshot. The output schema documents
    `snapshot` as 'title, body, and media' but leaves inner properties open
    ('other properties may be included'); body may be a dict with .text."""
    body = snap.get("body")
    if isinstance(body, dict):
        return as_str(body.get("text") or body.get("description"))
    return as_str(body) or as_str(snap.get("text") or snap.get("description"))


def _fb_thumb_candidates(snap: dict) -> list:
    """Image + video-preview URLs from the snapshot creatives.

    Field names per the actor's real output (see Bug-1 spec): images[]
    carry original_image_url, videos[] carry video_preview_image_url; the
    schema leaves snapshot open, so common spellings are accepted too."""
    cands: list = []

    def _add(v) -> None:
        v = as_str(v)
        if v and v not in cands:
            cands.append(v)

    images = snap.get("images")
    if isinstance(images, (dict, str)):
        images = [images]
    for img in images or []:
        if isinstance(img, str):
            _add(img)
        elif isinstance(img, dict):
            _add(
                img.get("original_image_url")
                or img.get("originalImageUrl")
                or img.get("resized_image_url")
                or img.get("url")
            )
    videos = snap.get("videos")
    if isinstance(videos, (dict, str)):
        videos = [videos]
    for vid in videos or []:
        if isinstance(vid, str):
            _add(vid)
        elif isinstance(vid, dict):
            _add(
                vid.get("video_preview_image_url")
                or vid.get("videoPreviewImageUrl")
                or vid.get("preview_image_url")
            )
    return cands


def _normalize_meta_ads_row(r: dict, platform: str, source_key: str) -> tuple:
    """Meta Ad Library rows are LIST-view metadata; the creative (ad copy,
    media, destination link) lives in the nested `snapshot` object, which the
    actor populates when per-ad detail fetching is enabled (input flag
    `isDetailsPerAd`, verified in the actor's input schema 2026-12).

    Relaxed validator (per spec): product name is NOT mandatory — keep rows
    with (an image or video preview) AND (link_url or ad body text).
    Display name: snapshot page name -> first line of ad body -> "Ad {id}".
    Post URL: snapshot link_url -> Ad Library URL built from the ad id.
    Platform tag: publisher platforms as-is (Instagram placements come from
    this same source)."""
    snap = r.get("snapshot")
    if not isinstance(snap, dict):
        snap = {}
    ad_id = as_str(r.get("adArchiveID") or r.get("adArchiveId") or r.get("adId"))
    body_text = _fb_body_text(snap)
    link_url = as_str(
        snap.get("link_url") or snap.get("linkUrl") or r.get("link_url") or r.get("linkUrl")
    )
    thumbs = _fb_thumb_candidates(snap)
    if not thumbs:
        return None, "no_creative"
    if not link_url and not body_text:
        return None, "no_link_or_ad_copy"
    post_url = link_url or (f"{_FB_AD_LIBRARY_URL}{ad_id}" if ad_id else "")
    if not post_url:
        return None, "no_post_url"
    name = as_str(snap.get("page_name") or snap.get("pageName") or r.get("pageName"))
    if not name and body_text:
        name = body_text.strip().splitlines()[0][:120]
    if not name:
        name = f"Ad {ad_id}" if ad_id else ""
    plat_field = (
        snap.get("publisher_platforms")
        or r.get("publisherPlatform")
        or r.get("publisher_platforms")
    )
    if isinstance(plat_field, str):
        plat_field = [plat_field]
    platforms = [str(p).strip().lower() for p in (plat_field or []) if str(p).strip()] or [
        "facebook"
    ]
    now = time.time()
    return {
        "id": as_str(r.get("id") or f"{source_key}:{ad_id or post_url}"),
        "product_name": name,
        "source_platform": platform,
        "source_key": source_key,
        "content_url": post_url,
        "platforms": platforms,
        "engagement_metrics": {
            "views": 0,
            "likes": 0,
            "comments": 0,
            "shares": 0,
            "sold_count": 0,
        },
        "thumbnail_image_url": thumbs[0],
        "thumbnail_candidates": thumbs,
        "seller_info": "",
        "keyword": as_str(r.get("keyword")),
        "date_scraped": now,
        "date_first_seen": now,
        "image_hash": None,
        "baseline_engagement_score": None,
    }, None


def _normalize_row_ex(r: dict, platform: str, source_key: str) -> tuple:
    """Normalize one raw actor row -> (row | None, reject_reason | None).

    Every rejection carries a structured reason code (surfaced per source in
    the status table), never just a log line."""
    if source_key == "meta-ads":
        return _normalize_meta_ads_row(r, platform, source_key)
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
        return None, "missing_name_or_url"
    now = time.time()
    thumb = as_str(
        r.get("thumbnail_image_url")
        or r.get("thumbnailUrl")
        or r.get("imageUrl")
        or r.get("cover")
    )
    row = {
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
        "thumbnail_image_url": thumb,
        "thumbnail_candidates": [thumb] if thumb else [],
        "seller_info": as_str(r.get("seller_info") or r.get("authorName") or r.get("author")),
        "keyword": as_str(r.get("keyword")),
        "date_scraped": now,
        "date_first_seen": now,
        "image_hash": None,
        "baseline_engagement_score": None,
    }
    return row, None


def _normalize_row(r: dict, platform: str, source_key: str) -> dict | None:
    row, _reason = _normalize_row_ex(r, platform, source_key)
    return row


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
                "rejection_reasons": [],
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
                reject_reasons: dict = {}
                for r in items:
                    row, reason = _normalize_row_ex(r, platform, key)
                    if row:
                        raw.append(row)
                        entry["kept"] += 1
                    else:
                        code = reason or "unknown"
                        reject_reasons[code] = reject_reasons.get(code, 0) + 1
                entry["rejection_reasons"] = [
                    {"reason": k, "count": v}
                    for k, v in sorted(reject_reasons.items(), key=lambda kv: -kv[1])
                ]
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
