"""Discovery-only test path — locks the promise that it runs stage 1 + 2 ONLY.

Sourcing (stage 3), review-store writes (stage 4), sheet/Supabase writers, and
import/sync must never be touched by the Discovery-only test. All demo/mocked —
no external calls.
"""

import json
import time

from trendscout import pipeline, stage3_source, stage4_review, sheets
from trendscout.web import COOKIE_NAME, handle, sign_session

PW = "discovery-test-pin-123456"


def _authed():
    exp = int(time.time()) + 3600
    return {"Cookie": f"{COOKIE_NAME}={sign_session(PW, exp)}"}


def _boom(*_a, **_kw):
    raise AssertionError("discovery-only test must not touch sourcing/writes/imports")


def test_run_discovery_test_never_calls_sourcing_or_writes(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_SHEET_ID", raising=False)

    monkeypatch.setattr(stage3_source, "stage3_find_suppliers", _boom)
    monkeypatch.setattr(stage4_review, "stage4_write_to_review_sheet", _boom)
    monkeypatch.setattr(stage4_review, "sync_approvals", _boom)
    monkeypatch.setattr(sheets, "build_writer", _boom)

    cands = pipeline.run_discovery_test()
    assert cands  # demo catalog yields candidates with zero external calls
    c = cands[0]
    for key in ("product_name", "platforms", "content_links", "engagement_metrics", "scores"):
        assert key in c
    assert c["content_links"] and c["content_links"][0]["url"].startswith("http")
    assert "total" in c["scores"]


def test_discovery_test_endpoint_auth_and_render(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("APIFY_TOKEN", raising=False)

    cand = {
        "product_name": "Widget X",
        "keyword": "widget",
        "platforms": ["TikTok", "Reddit"],
        "content_links": [
            {"platform": "TikTok", "url": "https://www.tiktok.com/@a/video/1"},
            {"platform": "Reddit", "url": "https://www.reddit.com/r/x/comments/1"},
        ],
        "engagement_metrics": {
            "views": 1250000,
            "likes": 55000,
            "comments": 1200,
            "shares": 3000,
            "sold_count": 900,
        },
        "thumbnail_image_url": "https://img.example/t.jpg",
        "scores": {
            "total": 0.72,
            "engagement_growth_rate": 0.6,
            "cross_platform_mentions": 0.67,
            "google_trends_momentum": 0,
        },
    }

    # unauthenticated: 401 and the runner is never invoked
    called = []
    status, _h, _ = handle(
        "POST",
        "disc_test",
        {},
        secret=PW,
        data_dir=str(tmp_path),
        disc_runner=lambda item_limit=None: called.append(1) or [],
    )
    assert status == 401
    assert called == []

    # authenticated run: candidates returned + saved + rendered with evidence
    status, _h, body = handle(
        "POST",
        "disc_test",
        _authed(),
        secret=PW,
        data_dir=str(tmp_path),
        disc_runner=lambda item_limit=None: [cand],
    )
    assert status == 200
    resp = json.loads(body)
    assert resp["ok"] and resp["count"] == 1 and resp["mode"] == "DEMO"
    assert "Widget X" in (resp.get("panel_html") or "")  # response-driven render path

    saved = json.loads((tmp_path / "disc_test.json").read_text())
    assert saved["mode"] == "DEMO" and saved["count"] == 1

    status, _h, page = handle(
        "GET",
        "page",
        _authed(),
        secret=PW,
        state_reader=lambda: [],
        data_dir=str(tmp_path),
    )
    assert status == 200
    for needle in (
        "Discovery-only test results",
        "Widget X",
        "tiktok.com/@a/video/1",
        "reddit.com/r/x/comments/1",
        "1.2M views",
        "0.72",
        "DEMO",
        "no supplier sourcing",
    ):
        assert needle in page, needle


def test_dashboard_shows_labeled_discovery_test_button(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    status, _h, page = handle(
        "GET",
        "page",
        _authed(),
        secret=PW,
        state_reader=lambda: [],
        data_dir=str(tmp_path),
    )
    assert status == 200
    assert "Discovery-only test" in page
    assert "discTest" in page  # wired button handler
    assert "Run Research" in page  # normal pipeline button untouched
    assert "Sync approvals" in page  # nothing removed
    assert "id=discpanel" in page  # response-driven results container


def test_disc_test_surfaces_per_source_status_and_errors(tmp_path, monkeypatch):
    """Zero candidates must explain itself: per-source raw/kept counts, redacted
    errors, and first-item key names when rows were dropped by normalization."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    from trendscout import stage1_discover

    monkeypatch.setattr(
        stage1_discover,
        "LAST_SOURCE_STATUS",
        [
            {
                "key": "reddit",
                "label": "Reddit niche subreddits",
                "platform": "Reddit",
                "actor": "apify~reddit-scraper",
                "input": {"searches": ["CoolGadgetsPhone"], "maxItems": 20},
                "raw": 5,
                "kept": 0,
                "sample_keys": ["title", "permalink", "authorName"],
                "error": "",
            },
            {
                "key": "tiktok",
                "label": "TikTok Shop / Creative Center",
                "platform": "TikTok",
                "actor": "clockworks~tiktok-scraper",
                "input": {"searchQueries": ["tiktok made me buy it"]},
                "raw": 0,
                "kept": 0,
                "sample_keys": [],
                "error": "actor timed out after 90s",
            },
        ],
    )
    status, _h, body = handle(
        "POST",
        "disc_test",
        _authed(),
        secret=PW,
        data_dir=str(tmp_path),
        disc_runner=lambda item_limit=None: [],
    )
    assert status == 200
    resp = json.loads(body)
    assert resp["count"] == 0
    assert len(resp["sources"]) == 2
    panel = resp["panel_html"]
    assert "apify~reddit-scraper" in panel
    assert "first item keys: title, permalink, authorName" in panel
    assert "actor timed out after 90s" in panel
    assert "No candidates returned." in panel


def test_normalize_accepts_common_actor_url_fields():
    from trendscout.stage1_discover import _normalize_row

    for key in ("productUrl", "webVideoUrl", "shareUrl", "postUrl"):
        row = _normalize_row({"title": "Widget", key: "https://x.example/p/1"}, "TikTok", "tiktok")
        assert row is not None, key
        assert row["content_url"] == "https://x.example/p/1"


def test_demo_run_records_source_status(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    from trendscout import pipeline, stage1_discover

    cands = pipeline.run_discovery_test()
    assert cands
    demo_rows = [s for s in stage1_discover.LAST_SOURCE_STATUS if s["key"] == "demo"]
    assert demo_rows and demo_rows[0]["kept"] > 0 and demo_rows[0]["error"] == ""


def test_actor_registry_matches_verified_apify_store():
    """Actor IDs + input field names verified against the Apify Store
    (2026-12). The live test previously died on dead IDs ('clockwork~…',
    'apify~pinterest-scraper', 'epctex~google-trends-scraper') and wrong
    input shapes — lock the working registry."""
    from trendscout.config import Config
    from trendscout.stage1_discover import SOURCES

    cfg = Config()
    assert cfg.actors["tiktok"] == "clockworks~tiktok-scraper"
    assert cfg.actors["meta-ads"] == "apify~facebook-ads-scraper"
    assert cfg.actors["pinterest"] == "memo23~pinterest-search-scraper"
    assert cfg.actors["reddit"] == "apify~reddit-scraper"
    assert cfg.actors["trends"] == "axiomworks~google-trends-scraper"

    inputs = {key: run_input for key, _l, _p, run_input in SOURCES}
    assert "searchQueries" in inputs["tiktok"] and inputs["tiktok"]["searchSection"] == "/video"
    assert inputs["meta-ads"]["startUrls"][0]["url"].startswith(
        "https://www.facebook.com/ads/library/"
    )
    # Detail fetching must be on, or rows carry list-view metadata only and
    # the `snapshot` creative object is missing (Bug 1).
    assert inputs["meta-ads"]["isDetailsPerAd"] is True
    assert inputs["pinterest"]["searchScope"] == "pins"
    assert inputs["trends"]["searchTerms"]
    assert inputs["reddit"]["startUrls"][0]["url"].startswith("https://www.reddit.com/r/")
    assert set(inputs) == {"tiktok", "meta-ads", "pinterest", "trends", "reddit"}


def test_disc_test_limit_passthrough_and_clamp(tmp_path, monkeypatch):
    """The items/source dropdown limit reaches the runner, clamped to 1..20."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    seen = []

    def runner(item_limit=None):
        seen.append(item_limit)
        return []

    status, _h, body = handle(
        "POST", "disc_test", _authed(), b"limit=3",
        secret=PW, data_dir=str(tmp_path), disc_runner=runner,
    )
    assert status == 200
    assert seen[-1] == 3
    assert json.loads(body)["limit"] == 3

    status, _h, _ = handle(
        "POST", "disc_test", _authed(), b"limit=999",
        secret=PW, data_dir=str(tmp_path), disc_runner=runner,
    )
    assert status == 200 and seen[-1] == 20  # clamped

    status, _h, _ = handle(
        "POST", "disc_test", _authed(), b"",
        secret=PW, data_dir=str(tmp_path), disc_runner=runner,
    )
    assert status == 200 and seen[-1] == 2  # default

    saved = json.loads((tmp_path / "disc_test.json").read_text())
    assert saved["limit"] == 2


def test_limited_input_caps_per_source_fields():
    from trendscout.stage1_discover import _limited_input

    src = {"searchQueries": ["x"], "resultsPerPage": 20}
    out = _limited_input(src, 2)
    assert out["resultsPerPage"] == 2
    assert src["resultsPerPage"] == 20  # original untouched
    assert _limited_input(src, None) == src  # None = configured limits (Run Research)
    assert _limited_input({"resultsLimit": 20, "maxItems": 20}, 5) == {
        "resultsLimit": 5,
        "maxItems": 5,
    }
    assert _limited_input({"maxItems": 3}, 10)["maxItems"] == 3  # never raises the cap
    assert _limited_input({"startUrls": []}, 2) == {"startUrls": []}  # no count field


def test_dashboard_has_items_per_source_dropdown(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    status, _h, page = handle(
        "GET", "page", _authed(), secret=PW,
        state_reader=lambda: [], data_dir=str(tmp_path),
    )
    assert status == 200
    assert "id=discLimit" in page
    assert "<option selected>2</option>" in page
    assert "Run Research" in page  # normal pipeline untouched


def test_meta_ads_snapshot_normalization():
    """FB rows: creative lives in `snapshot` (enabled via isDetailsPerAd).
    Name is NOT mandatory; keep rule = (image|video preview) AND
    (link_url | body text). All field names verified against the actor's
    documented output schema + the Bug-1 spec (2026-12)."""
    from trendscout.stage1_discover import _normalize_row_ex

    row_full = {
        "adArchiveID": "987654321098765",
        "pageName": "Top Gadgets",
        "publisherPlatform": ["facebook", "instagram"],
        "snapshot": {
            "page_name": "Top Gadgets",
            "body": {"text": "This gadget sells out weekly!\nGrab yours now."},
            "link_url": "https://shop.example.com/gadget",
            "images": [{"original_image_url": "https://cdn.example.com/a.jpg"}],
            "videos": [{"video_preview_image_url": "https://cdn.example.com/v.jpg"}],
        },
    }
    row, reason = _normalize_row_ex(row_full, "Meta Ads", "meta-ads")
    assert reason is None
    assert row["product_name"] == "Top Gadgets"
    assert row["content_url"] == "https://shop.example.com/gadget"
    assert row["thumbnail_image_url"] == "https://cdn.example.com/a.jpg"
    assert row["thumbnail_candidates"] == [
        "https://cdn.example.com/a.jpg",
        "https://cdn.example.com/v.jpg",
    ]
    assert row["platforms"] == ["facebook", "instagram"]

    # No page name -> first line of ad body text; no link_url -> library URL.
    row2, _ = _normalize_row_ex(
        {
            "adArchiveId": "111",
            "snapshot": {
                "body": {"text": "First line here\nsecond"},
                "images": [{"original_image_url": "https://cdn.example.com/b.jpg"}],
            },
        },
        "Meta Ads",
        "meta-ads",
    )
    assert row2["product_name"] == "First line here"
    assert row2["content_url"] == "https://www.facebook.com/ads/library/?id=111"
    assert row2["platforms"] == ["facebook"]

    # No name at all -> "Ad {id}"; name is never mandatory to KEEP the row.
    row3, _ = _normalize_row_ex(
        {
            "adArchiveID": "222",
            "snapshot": {
                "link_url": "https://shop.example.com/x",
                "videos": [{"video_preview_image_url": "https://cdn.example.com/c.jpg"}],
            },
        },
        "Meta Ads",
        "meta-ads",
    )
    assert row3["product_name"] == "Ad 222"

    # Structured rejection reasons (never silent drops).
    assert _normalize_row_ex(
        {"adArchiveID": "3", "snapshot": {"link_url": "https://x"}}, "Meta Ads", "meta-ads"
    ) == (None, "no_creative")
    assert _normalize_row_ex(
        {"adArchiveID": "4", "snapshot": {"images": [{"original_image_url": "https://c/x.jpg"}]}},
        "Meta Ads",
        "meta-ads",
    ) == (None, "no_link_or_ad_copy")
    # List-view row without a snapshot (the exact screenshot-3 failure).
    assert _normalize_row_ex(
        {"adArchiveID": "5", "categories": ["HOUSING"]}, "Meta Ads", "meta-ads"
    ) == (None, "no_creative")


def test_generic_rejection_reason_is_structured():
    from trendscout.stage1_discover import _normalize_row_ex

    row, reason = _normalize_row_ex({"title": "no url here"}, "TikTok", "tiktok")
    assert row is None and reason == "missing_name_or_url"


def test_merge_unions_platform_tags_and_thumbnail_candidates():
    from trendscout.stage2_score import merge_raw_items

    base = {
        "id": "a",
        "product_name": "Gadget",
        "source_platform": "Meta Ads",
        "source_key": "meta-ads",
        "content_url": "https://x/1",
        "platforms": ["facebook", "instagram"],
        "engagement_metrics": {
            "views": 0,
            "likes": 0,
            "comments": 0,
            "shares": 0,
            "sold_count": 0,
        },
        "thumbnail_image_url": "https://cdn/1.jpg",
        "thumbnail_candidates": ["https://cdn/1.jpg", "https://cdn/2.jpg"],
        "seller_info": "",
        "keyword": "",
        "date_scraped": 1.0,
        "date_first_seen": 1.0,
        "image_hash": None,
        "baseline_engagement_score": None,
    }
    merged = merge_raw_items([base])
    assert merged[0]["platforms"] == ["facebook", "instagram"]
    assert merged[0]["thumbnail_candidates"] == ["https://cdn/1.jpg", "https://cdn/2.jpg"]


def test_panel_shows_structured_rejection_reasons(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from trendscout.web import _disc_test_html

    html = _disc_test_html(
        {
            "finished_at": "now",
            "mode": "LIVE",
            "count": 0,
            "sources": [
                {
                    "key": "meta-ads",
                    "label": "Facebook Ads",
                    "actor": "apify~facebook-ads-scraper",
                    "input": {},
                    "raw": 2,
                    "kept": 0,
                    "sample_keys": [],
                    "error": "",
                    "rejection_reasons": [{"reason": "no_creative", "count": 2}],
                }
            ],
            "candidates": [],
        }
    )
    assert "no_creative" in html and "rejected" in html
