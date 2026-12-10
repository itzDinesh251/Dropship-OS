"""Stage 1 — Discovery. Scheduled scraping of trend sources via direct Apify
actor calls (TikTok Shop daily; Meta Ads, Pinterest, Trends, Reddit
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
import re
import time
from html import unescape

from .apify import as_num, as_str, run_actor
from .caption import clean_caption, meaningful_tokens
from .config import Config, get_config, pipeline_mode
from .demo_data import demo_trend_signals, generate_demo_raw_items, next_demo_run_idx

# Trend signals from the most recent stage-1 run (read by stage 2).
LAST_SIGNALS: list = []

# Normalizer-rejected raw rows of the most recent stage-1 run (raw row +
# structured reason + source), surfaced as structured REJECTED cards so a
# filtered row never silently vanishes (C-013 / KI-011).
LAST_REJECTED_ROWS: list = []

# Mock fixture (zero-cost discovery): raw rows in each actor's real output
# shape. USE_MOCK_DISCOVERY=true (env) or the "Load Mock Data" button skips
# EVERY external call and runs normalize -> score -> persist -> UI instead.
MOCK_FIXTURE = os.path.join(os.path.dirname(__file__), "discovery_mock_data.json")


def _mock_enabled(force_mock: bool = False) -> bool:
    if force_mock:
        return True
    return os.environ.get("USE_MOCK_DISCOVERY", "").strip().lower() in ("1", "true", "yes", "on")


def _load_mock_fixture() -> dict:
    try:
        with open(MOCK_FIXTURE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def feed_mode_of(cfg: Config | None = None, force_mock: bool = False) -> str:
    """What fed a run: 'mock' | 'demo' | 'live' (persisted on the run row)."""
    if _mock_enabled(force_mock):
        return "mock"
    return pipeline_mode(cfg)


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
#   reddit    apify~reddit-scraper             scrapeMode=posts (kills comments)/startUrls/maxPostsPerCommunity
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
        "Google Trends (related queries & topics)",
        "Google Trends",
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
            # Verified input schema (2026-12, actor rewritten 13 days prior):
            # scrapeMode 'posts' is THE comment killer (comments only exist in
            # 'comments' mode); maxPostsPerCommunity is the real cap. The old
            # maxItems/includeMediaLinks fields do not exist on this actor.
            "scrapeMode": "posts",
            "startUrls": [
                {"url": "https://www.reddit.com/r/shutupandtakemymoney/top/?t=week"},
                {"url": "https://www.reddit.com/r/CoolGadgets/top/?t=week"},
            ],
            "maxPostsPerCommunity": 20,
        },
    ),
]


_FB_AD_LIBRARY_URL = "https://www.facebook.com/ads/library/?id="


def _fb_body_text(snap: dict) -> str:
    """Ad copy from the creative snapshot (output schema: 'title, body, and
    media'; body may be a dict with .text)."""
    body = snap.get("body")
    if isinstance(body, dict):
        return as_str(body.get("text") or body.get("description"))
    return as_str(body) or as_str(snap.get("text") or snap.get("description"))


def _fb_caption_text(snap: dict) -> str:
    cap = snap.get("caption")
    if isinstance(cap, dict):
        return as_str(cap.get("text") or cap.get("description"))
    return as_str(cap)


def _url_from_text(text: str) -> str:
    m = re.search(r"https?://[^\s\"'<>]+", text or "")
    return m.group(0) if m else ""


def _fb_thumb_candidates(snap: dict) -> list:
    """Image + video-preview + card URLs from the snapshot creatives.

    Field names verified against the actor's real output (2026-12):
    images[].originalImageUrl (or resizedImageUrl), videos[].videoPreviewImageUrl,
    cards[].originalImageUrl. The schema leaves snapshot open ('other properties
    may be included'), so both camelCase and snake_case spellings are accepted."""
    cands: list = []

    def _add(v) -> None:
        v = as_str(v)
        if v and v not in cands:
            cands.append(v)

    def _each(obj):
        if isinstance(obj, (dict, str)):
            obj = [obj]
        return obj or []

    for img in _each(snap.get("images")):
        if isinstance(img, str):
            _add(img)
        elif isinstance(img, dict):
            _add(
                img.get("originalImageUrl")
                or img.get("original_image_url")
                or img.get("resizedImageUrl")
                or img.get("resized_image_url")
                or img.get("url")
            )
    for vid in _each(snap.get("videos")):
        if isinstance(vid, str):
            _add(vid)
        elif isinstance(vid, dict):
            _add(
                vid.get("videoPreviewImageUrl")
                or vid.get("video_preview_image_url")
                or vid.get("preview_image_url")
            )
    for card in _each(snap.get("cards")):
        if isinstance(card, str):
            _add(card)
        elif isinstance(card, dict):
            _add(
                card.get("originalImageUrl")
                or card.get("original_image_url")
                or card.get("resizedImageUrl")
                or card.get("resized_image_url")
                or card.get("url")
            )
    return cands


def _post_created_ts(src: dict) -> float | None:
    """Post creation time from the clockworks-family TikTok output — the
    verified fields are `createTime` (Unix seconds) and `createTimeISO`
    (ISO-8601 UTC); both documented in the actor's output schema (2026-12).
    Nothing else is trusted here (C-015)."""
    v = src.get("createTime")
    try:
        if v is not None and float(v) > 0:
            return float(v)
    except (TypeError, ValueError):
        pass
    s = as_str(src.get("createTimeISO"))
    if s:
        try:
            from datetime import datetime

            return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


def _max_post_age_days() -> float:
    try:
        return float(get_config().max_post_age_days)
    except Exception:
        return 30.0


def _pctl(vals: list, q: float):
    if not vals:
        return None
    s = sorted(vals)
    return s[min(len(s) - 1, max(0, round(q * (len(s) - 1))))]


def _measurements(rows: list, est_charge: str = "") -> dict:
    """B1 — visible measurement ONLY (never filters or ranks): p50/p90 of
    views and post age plus sample cleaned names, per source."""
    views = []
    for r in rows:
        v = (r.get("engagement_metrics") or {}).get("views") or 0
        if v:
            views.append(v)
    ages = [r["post_age_days"] for r in rows if r.get("post_age_days") is not None]
    samples: list = []
    for r in rows:
        n = clean_caption(r.get("product_name", "")) or r.get("product_name", "")
        if n and n not in samples:
            samples.append(n)
        if len(samples) >= 10:
            break
    return {
        "views_p50": _pctl(views, 0.5),
        "views_p90": _pctl(views, 0.9),
        "age_p50": _pctl(ages, 0.5),
        "age_p90": _pctl(ages, 0.9),
        "sample_names": samples,
        "est_charge": est_charge,
    }


def _normalize_meta_ads_row(r: dict, platform: str, source_key: str) -> tuple:
    """Meta Ad Library rows are LIST-view metadata; the creative (ad copy,
    media, destination link) lives in the nested `snapshot` object, populated
    when per-ad detail fetching is enabled (input flag `isDetailsPerAd`).

    Relaxed validator: product name is NOT mandatory — keep rows with (an
    image or video preview) AND (link_url or ad body text).
    Display name: snapshot title -> first line of ad body -> page name ->
    "Meta Ad #{adArchiveID}".
    Post URL: snapshot link_url -> Ad Library URL built from the ad id.
    Store URL: snapshot linkUrl (or a URL inside caption).
    Platform tag: publisher platforms as-is (Instagram placements come from
    this same source)."""
    snap = r.get("snapshot")
    if not isinstance(snap, dict):
        snap = {}
    ad_id = as_str(r.get("adArchiveID") or r.get("adArchiveId") or r.get("adId"))
    body_text = _fb_body_text(snap)
    caption_text = _fb_caption_text(snap)
    link_url = as_str(
        snap.get("link_url") or snap.get("linkUrl") or r.get("link_url") or r.get("linkUrl")
    )
    thumbs = _fb_thumb_candidates(snap)
    if not thumbs:
        return None, "no_creative"
    if not link_url and not body_text and not caption_text:
        return None, "no_link_or_ad_copy"  # keep rule: creative AND (link | ad copy)
    post_url = link_url or (f"{_FB_AD_LIBRARY_URL}{ad_id}" if ad_id else "")
    if not post_url:
        return None, "no_post_url"
    product_url = (
        as_str(snap.get("linkUrl") or snap.get("link_url"))
        or _url_from_text(caption_text)
        or as_str(r.get("linkUrl") or r.get("link_url"))
    )
    name_from_body = False
    name = as_str(snap.get("title") or snap.get("page_name") or snap.get("pageName"))
    if not name and body_text:
        name = body_text.strip().splitlines()[0][:120]
        name_from_body = True
    if not name:
        name = as_str(r.get("pageName"))
    if not name:
        name = f"Meta Ad #{ad_id}" if ad_id else ""
    display_name = clean_caption(name) or name
    if name_from_body and len(meaningful_tokens(display_name)) < 2:
        return None, "no_product_text"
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
        "display_name": display_name,
        "raw_caption": name,
        "post_age_days": None,
        "date_posted": None,
        "source_platform": platform,
        "source_key": source_key,
        "content_url": post_url,
        "product_url": product_url,
        "platforms": platforms,
        "engagement_metrics": {
            "views": 0,
            "likes": 0,
            "comments": 0,
            "shares": 0,
            "saves": 0,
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


def _looks_like_image(url) -> bool:
    u = str(url or "").lower().split("?")[0]
    return any(u.endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif"))


def _oembed_thumb(src: dict) -> str:
    media = src.get("media") if isinstance(src.get("media"), dict) else {}
    oembed = media.get("oembed") if isinstance(media.get("oembed"), dict) else {}
    return as_str(oembed.get("thumbnail_url"))


def _pinterest_thumb(src: dict) -> str:
    """Pinterest pins carry an `images` size map (memo23 schema: original/large/…)."""
    images = src.get("images")
    if isinstance(images, dict):
        return as_str(
            images.get("original")
            or images.get("large")
            or images.get("url")
            or images.get("medium")
            or images.get("small")
        )
    return ""


def _external_store_url(src: dict) -> str:
    """contentUrl is the store/product link on external link-posts (Reddit
    schema: 'what the post links to'), but never when it's a media mirror."""
    u = as_str(src.get("contentUrl"))
    if not u.startswith("http"):
        return ""
    host = u.split("/")[2].lower() if len(u.split("/")) > 2 else ""
    if any(d in host for d in ("reddit.com", "redd.it", "redditstatic.com", "redditmedia.com")):
        return ""
    return u


def _normalize_row_ex(r: dict, platform: str, source_key: str) -> tuple:
    """Normalize one raw actor row -> (row | None, reject_reason | None).

    Every rejection carries a structured reason code (surfaced per source in
    the status table), never just a log line. Some actors nest post fields
    (e.g. Reddit's post object) — top-level keys win."""
    if source_key == "meta-ads":
        return _normalize_meta_ads_row(r, platform, source_key)
    if "postId" in r or "parentCommentId" in r:
        return None, "comment_item"  # Reddit comment rows are not products
    post = r.get("post") if isinstance(r.get("post"), dict) else {}
    src = {**post, **r}
    name = ""
    name_src = ""
    for _field in (
        "product_name", "title", "productName", "desc", "caption",
        "headline", "postTitle", "pageName", "text", "query",
    ):
        _v = as_str(src.get(_field))
        if _v:
            name, name_src = _v, _field
            break
    url = as_str(
        src.get("content_url")
        or src.get("url")
        or src.get("link")
        or src.get("video_url")
        or src.get("productUrl")
        or src.get("webVideoUrl")
        or src.get("shareUrl")
        or src.get("postUrl")
        or src.get("permalink")
        or src.get("postLink")
        or src.get("adLinkUrl")
        or src.get("adSnapshotUrl")
        or src.get("linkUrl")
        or src.get("landingPageUrl")
        or src.get("sourceUrl")
    )
    if not name:
        body = as_str(src.get("body"))
        if body:
            name = body.strip().splitlines()[0][:120]
            name_src = "body"
    if not name or not url:
        return None, "missing_name_or_url"
    # A2 — caption cleaning for DISPLAY name and similarity input ONLY; the
    # stored product_name (and therefore slug()/canonical_key) is untouched.
    raw_caption = name
    display_name = clean_caption(name) or name
    if name_src in ("desc", "caption", "text", "body") and len(meaningful_tokens(display_name)) < 2:
        return None, "no_product_text"
    # A4 — post age from the verified createTime/createTimeISO fields.
    created_ts = _post_created_ts(src)
    post_age_days = round((time.time() - created_ts) / 86400.0, 2) if created_ts else None
    if post_age_days is not None and post_age_days > _max_post_age_days():
        return None, "stale_post"
    video_meta = src.get("videoMeta") if isinstance(src.get("videoMeta"), dict) else {}
    slideshow = src.get("slideshowImageLinks")
    if isinstance(slideshow, dict):
        slideshow = [slideshow]
    first_slide = (
        slideshow[0] if isinstance(slideshow, list) and slideshow and isinstance(slideshow[0], dict) else {}
    )
    thumb = as_str(
        src.get("thumbnail_image_url")
        or src.get("thumbnailUrl")
        or src.get("imageUrl")
        or src.get("cover")
        or src.get("thumbnail")
        or _pinterest_thumb(src)
        or video_meta.get("coverUrl")
        or video_meta.get("originalCoverUrl")
        or (src.get("url") if _looks_like_image(src.get("url")) else "")
        or (src.get("contentUrl") if _looks_like_image(src.get("contentUrl")) else "")
        or first_slide.get("tiktokLink")
        or first_slide.get("downloadLink")
        or _oembed_thumb(src)
    )
    thumb = unescape(thumb) if thumb else ""  # Reddit thumbs carry &amp; entities
    now = time.time()
    row = {
        "id": as_str(src.get("id") or f"{source_key}:{url}"),
        "product_name": name,
        "display_name": display_name,
        "raw_caption": raw_caption,
        "post_age_days": post_age_days,
        "date_posted": created_ts,
        "source_platform": platform,
        "source_key": source_key,
        "content_url": url,
        "product_url": as_str(
            src.get("productUrl")
            or src.get("product_url")
            or src.get("storeUrl")
            or src.get("link")
            or _external_store_url(src)
        ),
        "engagement_metrics": {
            "views": as_num(src.get("views") or src.get("playCount") or src.get("videoPlayCount")),
            "likes": as_num(
                src.get("likes")
                or src.get("diggCount")
                or src.get("upVotes")
                or src.get("ups")
                or src.get("saves")
                or src.get("collectCount")
                or src.get("reactions")
                or src.get("score")
            ),
            "comments": as_num(
                src.get("comments")
                or src.get("commentCount")
                or src.get("numberOfComments")
                or src.get("commentsCount")
                or src.get("numComments")
            ),
            "shares": as_num(
                src.get("shares") or src.get("shareCount") or src.get("repin_count") or src.get("repins")
            ),
            "saves": as_num(src.get("saves") or src.get("collectCount")),
            "sold_count": as_num(
                src.get("soldCount") or src.get("sold") or src.get("sales")
                or src.get("itemsSold") or src.get("totalSold") or src.get("salesVolume")
            ),
        },
        "thumbnail_image_url": thumb,
        "thumbnail_candidates": [thumb] if thumb else [],
        "seller_info": as_str(src.get("seller_info") or src.get("authorName") or src.get("author")),
        "keyword": as_str(src.get("keyword")),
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
_LIMIT_KEYS = ("resultsPerPage", "resultsLimit", "maxItems", "maxPostsPerCommunity", "productsPerSearch")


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


def _effective_item_limit(effective_input: dict, item_limit: int | None) -> int:
    """Our own per-source item cap, enforced in the pipeline immediately
    after fetching for EVERY source. Actor params are a cost optimization;
    this slice is the correctness guarantee (an actor can balloon items —
    e.g. Reddit comments arriving as dataset rows)."""
    vals = []
    for key in _LIMIT_KEYS:
        if key in effective_input:
            try:
                vals.append(int(effective_input[key]))
            except (TypeError, ValueError):
                pass
    if vals:
        return max(1, min(vals))
    return max(1, int(item_limit)) if item_limit else 100


def _with_search_inputs(run_input: dict, key: str, cfg: Config) -> dict:
    """A5 — TikTok fetches the hashtag feed AND the existing text query
    (C-013: the current query is never removed). `hashtags` is a VERIFIED
    input field on clockworks~tiktok-scraper (input schema, 2026-12: 'one or
    more TikTok hashtags'); `resultsPerPage` is the per-hashtag cap."""
    out = dict(run_input)
    if key == "tiktok":
        tags = [str(t).strip().lstrip("#") for t in (cfg.tiktok_hashtags or []) if str(t).strip()]
        if tags:
            out["hashtags"] = tags
        # A5: per-tag result cap stays within the limit clamp (1..20).
        try:
            _rpp = out.get("resultsPerPage")
            out["resultsPerPage"] = max(1, min(int(20 if _rpp is None else _rpp), 20))
        except (TypeError, ValueError):
            out["resultsPerPage"] = 20
    return out


def _source_cap(key: str, effective_input: dict, item_limit: int | None) -> int:
    """Our slice. With an explicit test limit (the dashboard 'items/source'
    dropdown) the historical per-source guarantee applies unchanged. On the
    full Run Research path (item_limit=None) TikTok keeps the actor's
    documented PER-TARGET yield: `resultsPerPage` is per hashtag/profile/
    search (A5: 'per-tag result cap stays within the limit clamp')."""
    cap = _effective_item_limit(effective_input, item_limit)
    if key == "tiktok" and item_limit is None:
        targets = len(effective_input.get("searchQueries") or []) + len(
            effective_input.get("hashtags") or []
        )
        return cap * max(1, targets)
    return cap


def _tiktok_est_charge(results: int) -> str:
    """A5 — estimated charge per run from the actor's pricing page (2026-12):
    'from $1.00 / 1,000 results' headline, tiered; $3.70/1k measured on the
    Free plan for plain results (no billed add-ons are used)."""
    return f"~${results * 3.70 / 1000:.3f}/run ({results} results x $3.70/1k; tiered $1.00-$3.70/1k)"


def stage1_discover_trends(
    cfg: Config | None = None, item_limit: int | None = None, force_mock: bool = False
) -> list:
    """Return Raw_Trend_Feed rows. Plain function — any trigger can call it.

    item_limit caps results per source (used by the Discovery-only test's
    dropdown); None keeps the configured per-source limits (Run Research).
    force_mock / USE_MOCK_DISCOVERY runs the local fixture with ZERO external
    calls (instant, $0) through the same normalize path."""
    cfg = cfg or get_config()
    mode = pipeline_mode(cfg)
    raw: list = []
    signals: list = []
    LAST_REJECTED_ROWS.clear()

    if _mock_enabled(force_mock):
        fixture = _load_mock_fixture()
        signals = list(fixture.get("signals") or [])
        status_rows = []
        for key, label, platform, _run_input in SOURCES:
            items = [r for r in (fixture.get(key) or []) if isinstance(r, dict)]
            reject_reasons: dict = {}
            kept = 0
            sample_keys = sorted(str(k) for k in items[0].keys())[:16] if items else []
            src_rows: list = []
            for r in items:
                row, reason = _normalize_row_ex(r, platform, key)
                if row:
                    raw.append(row)
                    src_rows.append(row)
                    kept += 1
                else:
                    code = reason or "unknown"
                    reject_reasons[code] = reject_reasons.get(code, 0) + 1
                    LAST_REJECTED_ROWS.append(
                        {"raw": r, "reason": code, "source_key": key, "platform": platform}
                    )
            status_rows.append(
                {
                    "key": key,
                    "label": label,
                    "platform": platform,
                    "actor": "MOCK · discovery_mock_data.json",
                    "input": {"mock": True},
                    "raw": len(items),
                    "kept": kept,
                    "sample_keys": sample_keys,
                    "error": "" if items else "no mock rows for this source",
                    "rejection_reasons": [
                        {"reason": k, "count": v}
                        for k, v in sorted(reject_reasons.items(), key=lambda kv: -kv[1])
                    ],
                    "measurements": _measurements(src_rows, "$0 (mock)"),
                    "status": "ok" if kept else ("ok_empty" if items else "failed"),
                }
            )
    elif mode == "demo":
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
                "rejection_reasons": [],
                "status": "ok" if raw else "ok_empty",
            }
        ]
    else:
        status_rows = []
        for key, label, platform, run_input in SOURCES:
            actor = cfg.actors.get(key)
            effective_input = _limited_input(_with_search_inputs(run_input, key, cfg), item_limit)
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
                entry["status"] = "failed"
                status_rows.append(entry)
                continue
            src_rows = []
            try:
                items = run_actor(cfg.apify_token, actor, effective_input)
                # Actor caps are a cost optimization; OUR slice is the
                # correctness guarantee (applies to every source, always).
                items = items[: _source_cap(key, effective_input, item_limit)]
                entry["raw"] = len(items)
                if items:
                    first = items[0] if isinstance(items[0], dict) else {}
                    entry["sample_keys"] = sorted(str(k) for k in first.keys())[:16]
                reject_reasons: dict = {}
                for r in items:
                    row, reason = _normalize_row_ex(r, platform, key)
                    if row:
                        raw.append(row)
                        src_rows.append(row)
                        entry["kept"] += 1
                    else:
                        code = reason or "unknown"
                        reject_reasons[code] = reject_reasons.get(code, 0) + 1
                        LAST_REJECTED_ROWS.append(
                            {"raw": r, "reason": code, "source_key": key, "platform": platform}
                        )
                entry["rejection_reasons"] = [
                    {"reason": k, "count": v}
                    for k, v in sorted(reject_reasons.items(), key=lambda kv: -kv[1])
                ]
            except Exception as err:
                # NEVER mix synthetic rows into a live feed — record and move on.
                entry["error"] = redact_secrets(str(err))[:300]
                print(f"[stage1] {key}: {entry['error']}")
            # Bug-3 status semantics: ok (fetched AND >=1 kept), ok_empty
            # (fetched fine, everything rejected — carries rejection_reasons),
            # failed (actor error / zero rows / timeout, with error detail).
            if entry["error"]:
                entry["status"] = "failed"
            elif not entry["raw"]:
                entry["status"] = "failed"
                entry["error"] = "no rows returned"
            elif entry["kept"]:
                entry["status"] = "ok"
            else:
                entry["status"] = "ok_empty"
                if not entry["rejection_reasons"]:
                    entry["rejection_reasons"] = [{"reason": "unknown", "count": entry["raw"]}]
            entry["measurements"] = _measurements(
                src_rows, _tiktok_est_charge(entry["raw"]) if key == "tiktok" else ""
            )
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
