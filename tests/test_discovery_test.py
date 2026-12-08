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
