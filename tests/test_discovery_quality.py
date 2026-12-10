"""Discovery quality Phase 1 (ticket #19) — A1-A5 behavior + C-004 golden
canonical keys + B1-B3 display helpers.

C-004: `slug()` / `normalize_name()` output and every fixture canonical key
must be byte-identical to the pre-change values (recorded golden list).
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

FIXTURE = json.loads(
    (Path(__file__).resolve().parent.parent / "trendscout" / "discovery_mock_data.json").read_text()
)

# C-004 GOLDEN — (source_key, slug(product_name)) for the 12 fixture rows,
# recorded from the pre-Phase-1 normalizer (2026-12-10). Must never drift.
GOLDEN_CANONICAL_KEYS = {
    ("tiktok", "portable-neck-fan-that-actually-works-tiktokmade-7lpp"),
    ("tiktok", "mini-blender-everyone-is-obsessed-kitchenfinds-a-vhcv"),
    ("tiktok", "sunset-projector-lamp-instant-cozy-room-roomdeco-epgh"),
    ("meta-ads", "mini-blender-that-broke-internet"),
    ("meta-ads", "glow-ice-roller-depuffing-hack-everyone-is-copyi-a1yx"),
    ("pinterest", "sunset-projector-lamp-aesthetic-room-decor"),
    ("pinterest", "portable-neck-fan-summer-essentials"),
    ("trends", "portable-neck-fan"),
    ("trends", "sunset-projector-lamp"),
    ("reddit", "magnetic-levitating-moon-lamp"),
    ("reddit", "magnetic-cable-organizer-box"),
    ("reddit", "self-stirring-smart-mug"),
}


def _prod(name, key, platforms=None, kw="", views=1000, ts=None):
    now = ts or time.time()
    return {
        "canonical_key": f"{key}:{name.lower().replace(' ', '-')}",
        "canonical_name": name,
        "product_name": name,
        "platforms": platforms or [key],
        "source_keys": [key],
        "keyword": kw,
        "content_links": [],
        "thumbnail_image_url": "",
        "engagement_metrics": {"views": views, "likes": 0, "comments": 0, "shares": 0},
        "items": [{"id": "i1", "baseline_engagement_score": 0}],
        "first_seen_ts": now,
    }


# ---------------------------------------------------------------- C-004 ----
def test_golden_canonical_keys_for_fixture_rows():
    """Every fixture row's (source_key, slug(product_name)) must equal the
    recorded pre-change value — A2/A3/A4 must not move canonical keys."""
    from trendscout.dedupe import slug
    from trendscout.stage1_discover import SOURCES, _normalize_row_ex

    platforms = {k: p for k, _l, p, _i in SOURCES}
    got = set()
    for key in ("tiktok", "meta-ads", "pinterest", "trends", "reddit"):
        for r in FIXTURE.get(key) or []:
            row, reason = _normalize_row_ex(r, platforms[key], key)
            assert reason is None, (key, reason)
            got.add((key, slug(row["product_name"])))
    assert got == GOLDEN_CANONICAL_KEYS


def test_normalize_name_and_slug_untouched():
    from trendscout.dedupe import normalize_name, slug

    assert slug("Mini Blender That Broke the Internet") == "mini-blender-that-broke-internet"
    assert normalize_name("  Sunset Projector Lamp!!  ") == "sunset projector lamp"
    assert slug("Portable Neck Fan That Actually Works! #tiktokmademebuyit #musthaves #fyp") == (
        "portable-neck-fan-that-actually-works-tiktokmade-7lpp"
    )


# ------------------------------------------------------------------ A1 ----
def test_a1_renorm_when_trend_signal_unavailable():
    """No matching trend rows for a candidate -> momentum must NOT silently
    contribute 0: total renormalises over the two real signals and the
    breakdown reports trend_signal='unavailable'."""
    from trendscout.scoring import score_products

    now = time.time()
    p = _prod("Mystery Gadget", "tiktok", views=10000, ts=now - 86400 * 10)
    out = score_products([p], [{"keyword": "totally unrelated", "momentum": 90}], threshold=0.0, top_n=5)
    s = out[0]["scores"]
    assert s["trend_signal"] == "unavailable"
    expected = round((s["engagement_growth_rate"] * 0.4 + s["cross_platform_mentions"] * 0.3) / 0.7, 4)
    assert s["total"] == expected


def test_a1_three_signal_formula_kept_when_signal_measured():
    from trendscout.scoring import score_products

    now = time.time()
    p = _prod("Gadget Pro Max", "tiktok", views=10000, ts=now - 86400 * 10)
    out = score_products([p], [{"keyword": "gadget pro", "momentum": 90}], threshold=0.0, top_n=5)
    s = out[0]["scores"]
    assert "trend_signal" not in s  # real signal -> marker absent
    assert s["google_trends_momentum"] == 0.9
    # Formula weights are LOCKED (40/30/30) — golden recompute.
    assert s["total"] == round(
        s["engagement_growth_rate"] * 0.4
        + s["cross_platform_mentions"] * 0.3
        + s["google_trends_momentum"] * 0.3,
        4,
    )


def test_a1_measured_zero_is_not_unavailable():
    """A matching signal with momentum 0 is a MEASURED zero — the normal
    formula applies (no renorm, no 'unavailable' marker)."""
    from trendscout.scoring import score_products

    p = _prod("Gadget Pro Max", "tiktok", views=10000, ts=time.time() - 86400 * 10)
    out = score_products([p], [{"keyword": "gadget pro", "momentum": 0}], threshold=0.0, top_n=5)
    s = out[0]["scores"]
    assert "trend_signal" not in s
    assert s["google_trends_momentum"] == 0.0


# ------------------------------------------------------------------ A2 ----
def test_a2_caption_cleaning_display_only():
    from trendscout.stage1_discover import _normalize_row_ex

    row, reason = _normalize_row_ex(
        {
            "text": "Portable neck fan that actually works! #tiktokmademebuyit #musthaves #fyp",
            "webVideoUrl": "https://www.tiktok.com/@u/video/1",
        },
        "TikTok",
        "tiktok",
    )
    assert reason is None
    assert row["display_name"] == "Portable neck fan that actually works"
    assert row["raw_caption"] == (
        "Portable neck fan that actually works! #tiktokmademebuyit #musthaves #fyp"
    )
    # C-004: stored name (hence slug / canonical key) untouched
    assert row["product_name"] == (
        "Portable neck fan that actually works! #tiktokmademebuyit #musthaves #fyp"
    )


def test_a2_title_like_names_not_cleaned():
    from trendscout.stage1_discover import _normalize_row_ex

    row, _ = _normalize_row_ex(
        {"title": "Portable Neck Fan — Summer Essentials", "url": "https://x/1"},
        "Pinterest",
        "pinterest",
    )
    assert row["display_name"] == row["product_name"]
    assert row["raw_caption"] == row["product_name"]


def test_a2_caption_without_product_text_rejected_structured():
    from trendscout.stage1_discover import _normalize_row_ex

    row, reason = _normalize_row_ex(
        {"text": "so real!! #fyp", "webVideoUrl": "https://www.tiktok.com/@u/video/9"},
        "TikTok",
        "tiktok",
    )
    assert row is None and reason == "no_product_text"


# ------------------------------------------------------------------ A3 ----
def test_a3_similarity_tokens_drop_generic_hashtags():
    from trendscout.caption import GENERIC_HASHTAG_TOKENS
    from trendscout.dedupe import similarity_tokens

    toks = set(similarity_tokens("Cute Cat Video #fyp #viral #trending"))
    assert not toks & GENERIC_HASHTAG_TOKENS
    assert {"cute", "cat", "video"} <= toks


def test_a3_generic_hashtag_overlap_never_merges_unrelated_products():
    from trendscout.dedupe import cluster_items, similarity_tokens

    nohash = lambda u: None  # noqa: E731 — image hash unavailable in test rows
    a = {"product_name": "Cute Cat Video #fyp #viral", "thumbnail_image_url": ""}
    b = {"product_name": "Sunset Projector Lamp #fyp #viral", "thumbnail_image_url": ""}
    # sharing ONLY generic hashtag tokens -> no overlap -> never merged
    assert not (set(similarity_tokens(a["product_name"])) & set(similarity_tokens(b["product_name"])))
    merged = cluster_items([a, b], nohash)
    assert len(merged) == 2

    # near-duplicate captions (real shared words) still merge
    c = {"product_name": "Cute Cat Video!! #fyp #trending", "thumbnail_image_url": ""}
    merged2 = cluster_items([a, c], nohash)
    assert len(merged2) == 1


# ------------------------------------------------------------------ A4 ----
def test_a4_post_created_ts_fields():
    from trendscout.stage1_discover import _post_created_ts

    ts = time.time() - 3600
    assert abs(_post_created_ts({"createTime": ts}) - ts) < 2
    iso = "2026-12-01T10:00:00.000Z"
    got = _post_created_ts({"createTimeISO": iso})
    assert got is not None and abs(got - time.mktime(time.gmtime(got))) < 1
    assert _post_created_ts({}) is None


def test_a4_stale_post_rejected_structured_and_visible():
    from trendscout.config import get_config
    from trendscout.stage1_discover import _normalize_row_ex

    old_ts = time.time() - 86400 * (get_config().max_post_age_days + 5)
    row, reason = _normalize_row_ex(
        {
            "text": "Portable neck fan that actually works! #musthaves",
            "webVideoUrl": "https://www.tiktok.com/@u/video/2",
            "createTime": old_ts,
        },
        "TikTok",
        "tiktok",
    )
    assert row is None and reason == "stale_post"


def test_a4_fresh_post_carries_age(monkeypatch):
    from trendscout.stage1_discover import _normalize_row_ex

    monkeypatch.setenv("MAX_POST_AGE_DAYS", "30")
    ts = time.time() - 86400 * 5
    row, reason = _normalize_row_ex(
        {
            "text": "Portable neck fan that actually works! #musthaves",
            "webVideoUrl": "https://www.tiktok.com/@u/video/3",
            "createTime": ts,
        },
        "TikTok",
        "tiktok",
    )
    assert reason is None
    assert row["post_age_days"] is not None and 4.9 < row["post_age_days"] < 5.2
    assert row["date_posted"] == ts


def test_a4_growth_velocity_uses_post_age():
    """No-baseline growth = volume / post age — a 10-day-old post with the
    same volume must outgrow a 50-day-old one (never '/ 1 day')."""
    from trendscout.scoring import score_products

    now = time.time()
    young = _prod("Young Thing", "tiktok", views=5000, ts=now)
    young["post_age_days"] = 10.0
    young["items"][0]["baseline_engagement_score"] = 5000  # delta == 0 -> age branch
    old = _prod("Old Thing", "tiktok", views=5000, ts=now)
    old["post_age_days"] = 50.0
    old["items"][0]["baseline_engagement_score"] = 5000
    out = score_products([young, old], [], threshold=0.0, top_n=5)
    by_name = {c["product_name"]: c["scores"] for c in out}
    assert by_name["Young Thing"]["engagement_growth_rate"] > by_name["Old Thing"]["engagement_growth_rate"]


# ------------------------------------------------------------------ A5 ----
def test_a5_hashtag_search_inputs(monkeypatch):
    from trendscout.config import Config
    from trendscout.stage1_discover import _with_search_inputs

    cfg = Config()
    monkeypatch.setenv("TIKTOK_HASHTAGS", "#tokfinds , coolgadgets ,")
    out = _with_search_inputs({"searchQueries": ["tiktok made me buy it"]}, "tiktok", Config())
    assert out["searchQueries"] == ["tiktok made me buy it"]  # C-013: kept
    assert out["hashtags"] == ["tokfinds", "coolgadgets"]  # '#' stripped, empties dropped
    # non-TikTok sources are untouched
    out2 = _with_search_inputs({"searchQueries": ["x"]}, "pinterest", Config())
    assert "hashtags" not in out2


def test_a5_per_tag_results_per_page_stays_in_limit_clamp():
    from trendscout.config import Config
    from trendscout.stage1_discover import _limited_input, _with_search_inputs

    out = _limited_input({"resultsPerPage": 10, "hashtags": ["a", "b"]}, 3)
    assert out["resultsPerPage"] == 3  # clamp to test limit
    # A5: per-tag cap is hard-clamped into the 1..20 limit clamp.
    clamped = _with_search_inputs({"resultsPerPage": 999}, "tiktok", Config())
    assert clamped["resultsPerPage"] == 20
    clamped2 = _with_search_inputs({"resultsPerPage": 0}, "tiktok", Config())
    assert clamped2["resultsPerPage"] == 1


def test_a5_source_cap_per_source_vs_per_target():
    from trendscout.stage1_discover import _source_cap

    from trendscout.stage1_discover import _limited_input

    inp = {
        "resultsPerPage": 20,
        "searchQueries": ["q"],
        "hashtags": ["a", "b", "c", "d", "e"],
    }
    # Disc-test dropdown: the per-source slice guarantee is unchanged
    # (input is clamped to the test limit first, exactly like the real flow).
    eff = _limited_input(inp, 2)
    assert _source_cap("tiktok", eff, 2) == 2
    # Run Research (no test limit): per-target yield (actor documents
    # resultsPerPage as per hashtag/profile/search).
    assert _source_cap("tiktok", inp, None) == 20 * 6
    # every other source: exact historical cap (clamped input first)
    effm = _limited_input({"resultsLimit": 99}, 2)
    assert _source_cap("meta-ads", effm, 2) == 2


def test_a5_est_charge_string():
    from trendscout.stage1_discover import _tiktok_est_charge

    s = _tiktok_est_charge(120)
    assert "~$0.444/run" in s and "$3.70/1k" in s and "$1.00-$3.70/1k" in s


# ---------------------------------------------------------------- B1-B3 ---
def test_b1_measurements_shape():
    from trendscout.stage1_discover import _measurements

    rows = [
        {
            "product_name": f"Product {i} #fyp",
            "engagement_metrics": {"views": v},
            "post_age_days": a,
        }
        for i, (v, a) in enumerate([(100, 2), (200, 4), (3000, 30)])
    ]
    m = _measurements(rows, "~$0.011/run (3 results x $3.70/1k)")
    assert m["views_p50"] == 200 and m["views_p90"] == 3000
    assert m["age_p50"] == 4 and m["age_p90"] == 30
    assert m["sample_names"] == ["Product 0", "Product 1", "Product 2"]  # cleaned
    assert m["est_charge"].startswith("~$0.011/run")
    assert _measurements([])["views_p50"] is None


def test_b2_save_share_rates_tiktok_only():
    from trendscout.web import _rates_html

    html_out = _rates_html({"views": 100, "saves": 5, "shares": 2}, "tiktok")
    assert "save_rate 5.00%" in html_out and "share_rate 2.00%" in html_out
    assert _rates_html({"views": 100, "saves": 5}, "pinterest") == ""
    assert _rates_html({"views": 0, "saves": 5}, "tiktok") == ""


def test_b3_product_cues_and_badge():
    from trendscout.caption import product_cues
    from trendscout.web import _product_badge_html

    cues = product_cues("Portable Neck Fan that actually works #fyp")
    assert "portable" in cues
    assert product_cues("so real!! #fyp") == []
    badge = _product_badge_html({"raw_caption": "Portable Neck Fan that actually works #fyp"})
    assert "likely product" in badge and "cues:" in badge
    badge2 = _product_badge_html({"raw_caption": "so real!! #fyp"})
    assert "unclear" in badge2


def test_candidate_row_blob_keeps_display_fields():
    """Display metadata rides in score_breakdown jsonb — DDL untouched."""
    from trendscout.discovery_store import candidate_row

    r = candidate_row(
        "run-1",
        {
            "canonical_key": "tiktok:x",
            "product_name": "Raw Name #fyp",
            "display_name": "Raw Name",
            "raw_caption": "Raw Name #fyp",
            "post_age_days": 3.5,
            "source_key": "tiktok",
            "source_platform": "TikTok",
            "platforms": ["tiktok"],
            "content_links": [],
            "engagement_metrics": {"views": 5, "saves": 2},
            "thumbnail_image_url": "",
            "scores": {"total": 0.7},
            "row_status": "kept",
        },
    )
    assert r["score_breakdown"]["_display_name"] == "Raw Name"
    assert r["score_breakdown"]["_raw_caption"] == "Raw Name #fyp"
    assert r["score_breakdown"]["_post_age_days"] == 3.5
    assert r["engagement"]["saves"] == 2
    assert "product_name" not in r["score_breakdown"]


def test_caption_helpers():
    from trendscout.caption import clean_caption, meaningful_tokens

    cleaned = clean_caption("Mini Blender everyone is obsessed with!! #kitchenfinds #amazonfinds")
    assert cleaned.startswith("Mini Blender")
    assert "amazonfinds" not in cleaned and "#" not in cleaned and "!!" not in cleaned
    # thin caption: exactly ONE meaningful token AFTER hashtag stripping
    # -> the normalizer rejects it (the check runs on cleaned text)
    assert meaningful_tokens(clean_caption("so real!! #fyp")) == ["real"]
    assert meaningful_tokens("Portable neck fan") == ["Portable", "neck", "fan"]
    assert clean_caption("Want this cool gadget? #tiktokshop") == "Want this cool gadget"
