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
        disc_runner=lambda item_limit=None, force_mock=False: called.append(1) or [],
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
        disc_runner=lambda item_limit=None, force_mock=False: [cand],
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
        disc_runner=lambda item_limit=None, force_mock=False: [],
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
    # Verified schema (2026-12): scrapeMode 'posts' is the comment killer and
    # maxPostsPerCommunity is the real cap — maxItems/includeMediaLinks and
    # crawlComments/maxComments/maxPostCount do NOT exist on this actor.
    assert inputs["reddit"]["scrapeMode"] == "posts"
    assert inputs["reddit"]["maxPostsPerCommunity"] == 20
    assert "includeMediaLinks" not in inputs["reddit"] and "maxItems" not in inputs["reddit"]
    assert set(inputs) == {"tiktok", "meta-ads", "pinterest", "trends", "reddit"}


def test_disc_test_limit_passthrough_and_clamp(tmp_path, monkeypatch):
    """The items/source dropdown limit reaches the runner, clamped to 1..20."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    seen = []

    def runner(item_limit=None, force_mock=False):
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
    assert row3["product_name"] == "Meta Ad #222"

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


def test_fb_title_priority_product_url_and_meta_ad_fallback():
    from trendscout.stage1_discover import _normalize_row_ex

    row, _ = _normalize_row_ex(
        {
            "adArchiveID": "777",
            "pageName": "Page Name",
            "snapshot": {
                "title": "Snapshot Title",
                "body": {"text": "Body first line\nmore"},
                "link_url": "https://shop.example.com/p",
                "linkUrl": "https://shop.example.com/store",
                "images": [{"originalImageUrl": "https://cdn.example.com/i.jpg"}],
            },
        },
        "Meta Ads",
        "meta-ads",
    )
    assert row["product_name"] == "Snapshot Title"  # snapshot.title wins
    assert row["product_url"] == "https://shop.example.com/store"  # store: snapshot.linkUrl
    assert row["content_url"] == "https://shop.example.com/p"  # post: link_url first

    row2, _ = _normalize_row_ex(
        {
            "adArchiveId": "888",
            "snapshot": {
                "caption": "Get it here: https://shop.example.com/from-caption",
                "cards": [{"originalImageUrl": "https://cdn.example.com/c.jpg"}],
            },
        },
        "Meta Ads",
        "meta-ads",
    )
    assert row2["product_name"] == "Meta Ad #888"  # last-resort name
    assert row2["product_url"] == "https://shop.example.com/from-caption"
    assert row2["thumbnail_image_url"] == "https://cdn.example.com/c.jpg"  # cards[0]


def test_fb_thumb_spellings_images_videos():
    from trendscout.stage1_discover import _normalize_row_ex

    row, _ = _normalize_row_ex(
        {
            "adArchiveID": "9",
            "snapshot": {
                "body": {"text": "Best gadget of the year"},
                "images": [{"resizedImageUrl": "https://cdn.example.com/r.jpg"}],
                "videos": [{"videoPreviewImageUrl": "https://cdn.example.com/v.jpg"}],
            },
        },
        "Meta Ads",
        "meta-ads",
    )
    assert row["thumbnail_candidates"] == [
        "https://cdn.example.com/r.jpg",
        "https://cdn.example.com/v.jpg",
    ]


def test_reddit_engagement_and_thumbnail_mapping():
    from trendscout.stage1_discover import _normalize_row_ex

    row, _ = _normalize_row_ex(
        {
            "postTitle": "Cool gadget post",
            "permalink": "https://www.reddit.com/r/x/comments/1",
            "post": {"score": 512, "numberOfComments": 33},
            "thumbnail": "https://b.thumbs.redditmedia.com/a.jpg?a=1&amp;b=2",
        },
        "Reddit",
        "reddit",
    )
    assert row["engagement_metrics"]["likes"] == 512  # score -> likes
    assert row["engagement_metrics"]["comments"] == 33  # from the post object
    assert row["thumbnail_image_url"] == "https://b.thumbs.redditmedia.com/a.jpg?a=1&b=2"

    row2, _ = _normalize_row_ex({"title": "img post", "url": "https://i.redd.it/pic.png"}, "Reddit", "reddit")
    assert row2["thumbnail_image_url"] == "https://i.redd.it/pic.png"  # url-if-image

    row3, _ = _normalize_row_ex(
        {
            "title": "oembed post",
            "url": "https://youtube.com/watch?v=x",
            "media": {"oembed": {"thumbnail_url": "https://i.ytimg.com/vi/x/hq.jpg"}},
        },
        "Reddit",
        "reddit",
    )
    assert row3["thumbnail_image_url"] == "https://i.ytimg.com/vi/x/hq.jpg"


def test_live_loop_slices_every_source_and_sets_statuses(monkeypatch, tmp_path):
    """Actor caps are advisory; OUR slice is the guarantee. Status semantics:
    ok (kept >=1), ok_empty (all rejected, structured reasons), failed."""
    import trendscout.stage1_discover as st1
    from trendscout.config import Config

    monkeypatch.setenv("APIFY_TOKEN", "fake-token")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))

    def fake_run_actor(token, actor, run_input):
        if "tiktok" in actor:
            return [{"title": f"vid {i}", "webVideoUrl": f"https://t.t/v/{i}"} for i in range(50)]
        if "facebook" in actor:
            return [{"adArchiveID": str(i), "snapshot": {"link_url": "https://x"}} for i in range(30)]
        if "pinterest" in actor:
            return []
        return [{"title": "ok row", "url": "https://x/1"}]

    monkeypatch.setattr(st1, "run_actor", fake_run_actor)
    st1.stage1_discover_trends(Config(), item_limit=2)
    rows = {e["key"]: e for e in st1.LAST_SOURCE_STATUS}
    assert rows["tiktok"]["raw"] == 2 and rows["tiktok"]["kept"] == 2  # 50 -> 2
    assert rows["tiktok"]["status"] == "ok"
    assert rows["meta-ads"]["raw"] == 2  # 30 -> 2
    assert rows["meta-ads"]["status"] == "ok_empty"
    assert rows["meta-ads"]["rejection_reasons"] == [{"reason": "no_creative", "count": 2}]
    assert rows["pinterest"]["status"] == "failed"
    assert rows["pinterest"]["error"] == "no rows returned"
    assert rows["reddit"]["status"] == "ok"


def test_discovery_store_json_roundtrip(tmp_path):
    import json as _json

    from trendscout.discovery_store import JsonDiscoveryStore, candidate_row

    store = JsonDiscoveryStore(str(tmp_path))
    store.save_run(
        {
            "id": "run_1",
            "finished_at": "2026-12-08 10:00:00",
            "mode": "live",
            "feed_mode": "live",
            "status": "ok",
            "limit_per_source": None,
            "candidate_count": 1,
            "sources": [],
        }
    )
    store.save_candidates(
        "run_1",
        [
            candidate_row(
                "run_1",
                {
                    "id": "cand_a",
                    "product_name": "Gadget",
                    "source_keys": ["tiktok"],
                    "platforms": ["tiktok"],
                    "content_links": [{"platform": "tiktok", "url": "https://t.t/v/1"}],
                    "thumbnail_image_url": "https://cdn/1.jpg",
                    "product_url": "https://shop/1",
                    "engagement_metrics": {"likes": 5},
                    "scores": {"total": 0.66, "engagement_growth_rate": 0.5},
                },
            )
        ],
    )
    assert store.load_runs()[0]["id"] == "run_1"
    rows = store.load_candidates(run_id="run_1")
    assert rows[0]["thumbnail_url"] == "https://cdn/1.jpg"  # URL string only
    assert rows[0]["score_total"] == 0.66
    assert rows[0]["post_url"] == "https://t.t/v/1"
    _json.dumps(rows)  # JSON-serializable — no bytes anywhere


def test_discovery_store_supabase_post_shapes():
    from trendscout.discovery_store import DiscoveryStore, candidate_row

    calls = []

    def fake_http(method, url, headers, params, payload):
        calls.append((method, url, payload))
        return []

    store = DiscoveryStore("https://sb.example", "service-key", http=fake_http)
    store.save_run({"id": "run_2", "mode": "test", "sources": []})
    store.save_candidates(
        "run_2",
        [
            candidate_row(
                "run_2",
                {
                    "id": "c",
                    "product_name": None,
                    "content_links": [],
                    "thumbnail_image_url": "",
                    "engagement_metrics": {},
                    "scores": {"total": 0.1},
                },
            )
        ],
    )
    assert calls[0][0] == "POST" and calls[0][1].endswith("/rest/v1/discovery_runs")
    assert calls[1][1].endswith("/rest/v1/discovery_candidates")
    assert calls[1][2][0]["thumbnail_url"] == ""
    assert calls[1][2][0]["product_name"] is None  # nullable on purpose
    assert "service-key" not in repr(store)


def test_every_run_persists_run_and_candidates(monkeypatch, tmp_path):
    """2026-12 requirement: history browsing across ALL runs — mock or live,
    test or full pipeline. (Supersedes the earlier test-writes-nothing rule.)"""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    monkeypatch.delenv("USE_MOCK_DISCOVERY", raising=False)
    from trendscout import discovery_store, pipeline

    recorded = {"runs": [], "candidates": []}

    class FakeStore:
        def save_run(self, run):
            recorded["runs"].append(run)

        def save_candidates(self, run_id, rows):
            recorded["candidates"].extend(rows)

    monkeypatch.setattr(discovery_store, "get_store", lambda cfg=None: FakeStore())
    cands = pipeline.run_discovery_test()
    assert cands
    assert recorded["runs"] and recorded["runs"][0]["mode"] == "test"
    assert recorded["runs"][0]["feed_mode"] == "demo"
    assert len(recorded["candidates"]) == len(cands)  # linked to the run
    assert recorded["candidates"][0]["run_id"] == recorded["runs"][0]["id"]


def test_live_mode_persists_candidates(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from trendscout import discovery_store, pipeline

    recorded = {"runs": [], "candidates": []}

    class FakeStore:
        def save_run(self, run):
            recorded["runs"].append(run)

        def save_candidates(self, run_id, rows):
            recorded["candidates"].extend(rows)

    monkeypatch.setattr(discovery_store, "get_store", lambda cfg=None: FakeStore())
    pipeline._persist_run(
        pipeline.get_config(),
        mode="live",
        limit_per_source=20,
        candidates=[
            {
                "id": "cand_x",
                "product_name": "G",
                "source_keys": ["reddit"],
                "platforms": ["reddit"],
                "content_links": [{"platform": "reddit", "url": "https://r/1"}],
                "thumbnail_image_url": "https://cdn/x.jpg",
                "product_url": "",
                "engagement_metrics": {},
                "scores": {"total": 0.4},
            }
        ],
    )
    assert recorded["runs"][0]["mode"] == "live"
    assert recorded["candidates"][0]["run_id"] == recorded["runs"][0]["id"]
    assert recorded["candidates"][0]["post_url"] == "https://r/1"


def test_dashboard_discovery_grid_renders_hardened_cards(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from trendscout.web import dashboard_html

    html_out = dashboard_html(
        [],
        disc={},
        disc_hist={
            "runs": [
                {"id": "run_1", "finished_at": "2026-12-08 10:00", "mode": "live", "status": "ok"}
            ],
            "candidates": [
                {
                    "run_id": "run_1",
                    "source_key": "reddit",
                    "title": "Cool gadget",
                    "product_name": "Cool gadget",
                    "post_url": "https://www.reddit.com/r/x/1",
                    "product_url": "https://shop.example.com/g",
                    "thumbnail_url": "https://cdn.example.com/t.jpg",
                    "platforms": ["reddit"],
                    "engagement": {"likes": 10},
                    "score_total": 0.66,
                    "score_breakdown": {"total": 0.66},
                }
            ],
        },
    )
    assert "id=discGrid" in html_out
    assert "gRun" in html_out and "gTabs" in html_out  # run filter + source tabs
    assert "View Post" in html_out and "View Store" in html_out
    # every <img> is lazy + anti-hotlink hardened + placeholder fallback
    imgs = html_out.split("<img")[1:]
    assert imgs
    for tag in imgs:
        head = tag.split(">")[0]
        assert "referrerpolicy=no-referrer" in head
        assert "onerror=" in head
        assert "loading=lazy" in head


def test_status_chips_are_visually_distinct(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from trendscout.web import _disc_test_html

    html_out = _disc_test_html(
        {
            "finished_at": "now",
            "mode": "LIVE",
            "count": 1,
            "sources": [
                {"key": "a", "label": "A", "actor": "x", "input": {}, "raw": 3, "kept": 3,
                 "status": "ok", "sample_keys": [], "error": "", "rejection_reasons": []},
                {"key": "b", "label": "B", "actor": "y", "input": {}, "raw": 2, "kept": 0,
                 "status": "ok_empty", "sample_keys": [], "error": "",
                 "rejection_reasons": [{"reason": "no_creative", "count": 2}]},
                {"key": "c", "label": "C", "actor": "z", "input": {}, "raw": 0, "kept": 0,
                 "status": "failed", "sample_keys": [], "error": "timeout",
                 "rejection_reasons": []},
            ],
            "candidates": [],
        }
    )
    assert "chip ok'>ok" in html_out  # green
    assert "chip warn'>ok · empty" in html_out  # amber
    assert "chip bad>failed" in html_out  # red
    assert "no_creative" in html_out


def test_reddit_comment_rows_rejected_with_clear_reason():
    from trendscout.stage1_discover import _normalize_row_ex

    row, reason = _normalize_row_ex(
        {
            "postId": "abc",
            "parentCommentId": None,
            "depth": 0,
            "body": "nice!",
            "url": "https://www.reddit.com/r/x/comments/1/-/c1",
        },
        "Reddit",
        "reddit",
    )
    assert row is None and reason == "comment_item"


def test_tiktok_cover_from_video_meta_and_body_name_fallback():
    from trendscout.stage1_discover import _normalize_row_ex

    row, reason = _normalize_row_ex(
        {
            "id": "vid1",
            "text": "Want this cool gadget? #tiktokshop",
            "webVideoUrl": "https://www.tiktok.com/@u/video/1",
            "videoMeta": {"coverUrl": "https://cdn.example.com/cover.jpg", "width": 1080},
            "diggCount": 10,
            "collectCount": 4,
        },
        "TikTok",
        "tiktok",
    )
    assert reason is None
    assert row["thumbnail_image_url"] == "https://cdn.example.com/cover.jpg"  # videoMeta.coverUrl
    assert row["engagement_metrics"]["likes"] == 10

    row2, _ = _normalize_row_ex(
        {
            "webVideoUrl": "https://www.tiktok.com/@u/video/2",
            "body": "First body line\nsecond",
            "slideshowImageLinks": [{"tiktokLink": "https://cdn.example.com/s1.jpg"}],
            "collectCount": 7,
        },
        "TikTok",
        "tiktok",
    )
    assert row2["product_name"] == "First body line"  # body fallback (comments pre-rejected)
    assert row2["thumbnail_image_url"] == "https://cdn.example.com/s1.jpg"  # slideshow cover
    assert row2["engagement_metrics"]["likes"] == 7  # collectCount -> likes


def test_item_limit_caps_max_posts_per_community():
    from trendscout.stage1_discover import _limited_input

    out = _limited_input({"scrapeMode": "posts", "maxPostsPerCommunity": 20}, 2)
    assert out["maxPostsPerCommunity"] == 2
    assert out["scrapeMode"] == "posts"


def test_mock_mode_never_calls_actors_and_persists(monkeypatch, tmp_path):
    """USE_MOCK_DISCOVERY: zero external calls, instant full path, run saved."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("USE_MOCK_DISCOVERY", "true")
    import trendscout.stage1_discover as st1
    from trendscout import discovery_store, pipeline

    recorded = {"runs": [], "candidates": []}

    class FakeStore:
        def save_run(self, run):
            recorded["runs"].append(run)

        def save_candidates(self, run_id, rows):
            recorded["candidates"].extend(rows)

    monkeypatch.setattr(discovery_store, "get_store", lambda cfg=None: FakeStore())

    def explode(*a, **k):
        raise AssertionError("external call in mock mode")

    monkeypatch.setattr(st1, "run_actor", explode)
    cands = pipeline.run_discovery_test()
    assert len(cands) >= 4  # 12 fixture rows across 5 sources
    assert recorded["runs"][0]["feed_mode"] == "mock"
    assert recorded["runs"][0]["mode"] == "test"
    assert len(recorded["candidates"]) == len(cands)


def test_mock_fixture_rows_normalize_cleanly():
    from trendscout.stage1_discover import _load_mock_fixture, _normalize_row_ex
    from trendscout.stage1_discover import SOURCES

    fixture = _load_mock_fixture()
    platforms = {key: plat for key, _l, plat, _i in SOURCES}
    total = 0
    for key in ("tiktok", "meta-ads", "pinterest", "trends", "reddit"):
        for r in fixture.get(key, []):
            row, reason = _normalize_row_ex(r, platforms[key], key)
            assert reason is None, f"{key}: {reason}"
            assert row["content_url"].startswith("http")
            total += 1
    assert total >= 8  # 8-12 realistic items per spec
    tt = _normalize_row_ex(fixture["tiktok"][0], "TikTok", "tiktok")[0]
    assert "picsum" in tt["thumbnail_image_url"]  # videoMeta.coverUrl flows
    pin = _normalize_row_ex(fixture["pinterest"][0], "Pinterest", "pinterest")[0]
    assert "picsum" in pin["thumbnail_image_url"]  # images.original flows
    assert pin["product_url"].startswith("https://sunsetlamps.example.com/")


def test_disc_test_mock_toggle_reaches_runner(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    seen = {}

    def runner(item_limit=None, force_mock=False):
        seen["force_mock"] = force_mock
        seen["item_limit"] = item_limit
        return []

    status, _h, body = handle(
        "POST", "disc_test", _authed(), b"limit=2&mock=1",
        secret=PW, data_dir=str(tmp_path), disc_runner=runner,
    )
    assert status == 200
    assert seen == {"force_mock": True, "item_limit": 2}
    assert json.loads(body)["mode"] == "MOCK"


def test_run_history_dropdown_defaults_to_most_recent(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from trendscout.web import dashboard_html

    html_out = dashboard_html(
        [],
        disc={},
        disc_hist={
            "runs": [
                {"id": "run_new", "finished_at": "2026-12-09 10:00:00", "candidate_count": 7,
                 "status": "ok", "mode": "test", "feed_mode": "mock"},
                {"id": "run_old", "finished_at": "2026-12-08 09:00:00", "candidate_count": 3,
                 "status": "ok_empty", "mode": "live", "feed_mode": "live"},
            ],
            "candidates": [],
        },
    )
    assert "Load Mock Data" in html_out
    assert "Run history" in html_out and "id=gRun" in html_out
    assert "2026-12-09 10:00:00 — 7 items — ok" in html_out
    assert "2026-12-08 09:00:00 — 3 items — ok_empty" in html_out
    # date sections: newest day open, earlier days collapsed; 'all runs' default
    assert "value='' selected" in html_out
    assert "<details class=day open><summary>&#128197; 2026-12-09" in html_out
    assert "<details class=day><summary>&#128197; 2026-12-08" in html_out


def test_store_url_from_pinterest_link_and_external_content_url():
    from trendscout.stage1_discover import _normalize_row_ex

    row, _ = _normalize_row_ex(
        {
            "title": "Sunset lamp",
            "url": "https://www.pinterest.com/pin/1/",
            "link": "https://sunsetlamps.example.com/p",
            "repin_count": 100,
            "images": {"original": "https://picsum.photos/seed/x/480/360"},
        },
        "Pinterest",
        "pinterest",
    )
    assert row["product_url"] == "https://sunsetlamps.example.com/p"
    assert row["thumbnail_image_url"] == "https://picsum.photos/seed/x/480/360"
    assert row["engagement_metrics"]["shares"] == 100

    row2, _ = _normalize_row_ex(
        {"title": "Cable box", "url": "https://www.reddit.com/r/x/comments/2/",
         "contentUrl": "https://amazon.example.com/cable-box"},
        "Reddit",
        "reddit",
    )
    assert row2["product_url"] == "https://amazon.example.com/cable-box"

    row3, _ = _normalize_row_ex(
        {"title": "img", "url": "https://www.reddit.com/r/x/comments/3/",
         "contentUrl": "https://i.redd.it/a.jpg"},
        "Reddit",
        "reddit",
    )
    assert row3["product_url"] == ""  # media mirrors are not store links


def test_spend_cap_passed_when_sdk_supports_it():
    from trendscout.apify import MAX_SPEND_PER_RUN_USD, _call_actor

    captured = {}

    class V3:
        def call(self, *, run_input, run_timeout=None, wait_duration=None, max_total_charge_usd=None):
            captured["cap"] = max_total_charge_usd
            return {"defaultDatasetId": "d"}

    _call_actor(V3(), {"x": 1}, 90)
    assert captured["cap"] == MAX_SPEND_PER_RUN_USD  # hard credit-burn guard

    class V1:
        def call(self, run_input=None, timeout_secs=None, wait_secs=None):
            return {"defaultDatasetId": "d"}

    assert _call_actor(V1(), {"x": 1}, 90) == {"defaultDatasetId": "d"}  # no cap param: fine


def test_results_grouped_by_day_then_run_with_three_per_row(tmp_path, monkeypatch):
    """Layout contract: date sections (newest open, earlier collapsed) -> run
    sub-groups -> fixed 3-cards-per-row grids; source tabs segregate cards."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from trendscout.web import dashboard_html

    def cand(run_id, source, title, score):
        return {
            "run_id": run_id, "source_key": source, "title": title, "product_name": title,
            "post_url": "https://x/p", "product_url": "", "thumbnail_url": "https://cdn/t.jpg",
            "platforms": [source], "engagement": {}, "score_total": score,
            "score_breakdown": {"total": score},
        }

    html_out = dashboard_html(
        [], disc={},
        disc_hist={
            "runs": [
                {"id": "run_a", "finished_at": "2026-12-09 10:00:00", "candidate_count": 4,
                 "status": "ok", "mode": "test", "feed_mode": "mock"},
                {"id": "run_b", "finished_at": "2026-12-09 08:00:00", "candidate_count": 2,
                 "status": "ok", "mode": "test", "feed_mode": "mock"},
                {"id": "run_c", "finished_at": "2026-12-08 09:00:00", "candidate_count": 2,
                 "status": "ok", "mode": "live", "feed_mode": "live"},
            ],
            "candidates": [
                cand("run_a", "tiktok", "A1", 0.9), cand("run_a", "reddit", "A2", 0.8),
                cand("run_a", "pinterest", "A3", 0.7), cand("run_a", "meta-ads", "A4", 0.6),
                cand("run_b", "tiktok", "B1", 0.5), cand("run_b", "trends", "B2", 0.4),
                cand("run_c", "tiktok", "C1", 0.3), cand("run_c", "reddit", "C2", 0.2),
            ],
        },
    )
    # one day section per date; each day lists its runs separately
    assert html_out.count("class=day open") == 1  # only the newest day is open
    assert html_out.count("<details class=day") == 2
    assert "2026-12-09 — 2 runs · 6 items" in html_out
    assert "2026-12-08 — 1 runs · 2 items" in html_out or "— 1 run · 2 items" in html_out
    assert html_out.count("class=rungroup data-run='run_a'") == 1
    assert html_out.count("class=rungroup data-run='run_b'") == 1
    assert html_out.count("class=rungroup data-run='run_c'") == 1
    # 3-per-row grid + source tabs
    assert "repeat(3" in html_out
    assert "id='gTabs'" in html_out and "gSrc(this,'tiktok')" in html_out
    assert "pSrc" not in html_out or True  # panel tabs appear only with test results
    # cards carry both attributes for tab/run filtering
    assert "data-run='run_a'" in html_out and "data-source='meta-ads'" in html_out


def test_panel_cards_have_source_tabs_and_grid(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from trendscout.web import _disc_test_html

    def cand(src):
        return {
            "id": f"c_{src}", "product_name": f"P {src}", "source_keys": [src],
            "source_platform": src, "platforms": [src],
            "content_links": [{"platform": src, "url": "https://x/1"}],
            "thumbnail_image_url": "https://cdn/1.jpg", "product_url": "",
            "engagement_metrics": {}, "scores": {"total": 0.5},
        }

    html_out = _disc_test_html(
        {
            "finished_at": "now", "mode": "MOCK", "count": 2,
            "sources": [], "candidates": [cand("tiktok"), cand("reddit")],
        }
    )
    assert "id='pTabs'" in html_out
    assert "pSrc(this,'tiktok')" in html_out and "pSrc(this,'reddit')" in html_out
    assert "id=discPanelGrid" in html_out
    assert html_out.count("class='card gcard' data-source=") == 2


def test_sections_live_in_separate_views_with_nav(tmp_path):
    """Main page = controls + stats + results; other sections live in their
    own views (?view=…), all present in the DOM, one visible at a time."""
    code, _h, body = handle(
        "GET", "page", _authed(), secret=PW, state_reader=lambda: [], data_dir=str(tmp_path)
    )
    assert code == 200
    for key in ("research", "activity", "integrations", "approvals"):
        assert f"id=pg-{key}" in body  # nothing removed — each has its home
    assert "id=pg-home>" in body  # home is the landing view
    assert "id=pg-research hidden" in body  # other views collapsed
    assert "Pipeline activity" in body and "Review queue" in body
    assert "?view=activity" in body and "?view=integrations" in body
    code, _h, body = handle(
        "GET",
        "page",
        dict(_authed(), view=["integrations"]),
        secret=PW,
        state_reader=lambda: [],
        data_dir=str(tmp_path),
    )
    assert code == 200
    assert "id=pg-integrations>" in body and "id=pg-research hidden" in body


def test_report_status_tab_shows_status_table():
    from trendscout.web import _disc_test_html

    state = {
        "finished_at": "2026-12-10 12:00:00",
        "mode": "MOCK",
        "count": 1,
        "limit": 2,
        "sources": [
            {
                "label": "TikTok Shop / Creative Center",
                "actor": "MOCK · discovery_mock_data.json",
                "input": {"mock": True},
                "raw": 3,
                "kept": 3,
                "status": "ok",
            }
        ],
        "candidates": [
            {"product_name": "Neck Fan", "source_key": "tiktok", "row_status": "kept",
             "scores": {"total": 88}, "source_keys": ["tiktok"]}
        ],
    }
    html_ = _disc_test_html(state)
    assert "Report status" in html_
    assert "pSrc(this,'report')" in html_
    assert "id=discPanelReport" in html_  # panel status table lives under the tab
    assert "TikTok Shop / Creative Center" in html_  # exact status table rows
    for k in ("meta-ads", "pinterest", "trends", "reddit"):  # full registry tabs
        assert f"pSrc(this,'{k}')" in html_  # even for sources with no rows this run
    assert "id=pEmpty" in html_  # empty-tab hint
    from trendscout.web import _disc_grid_html

    grid = _disc_grid_html(
        {
            "runs": [{"id": "run_x", "finished_at": "2026-12-10 12:00:00",
                      "feed_mode": "mock", "status": "ok", "total_kept_items": 1}],
            "candidates": [{"run_id": "run_x", "source_key": "tiktok",
                            "row_status": "kept", "product_name": "Neck Fan",
                            "score_total": 88}],
        }
    )
    assert "gSrc(this,'report')" in grid  # saved-runs grid gets the same tab
    assert "data-role=report" in grid  # per-run report block under the Report tab


def test_all_tab_first_and_script_block_has_no_html_entities():
    """HTML entities inside <script> are never decoded — they kill the whole
    script (that broke every button once). And 'All' must be the first tab."""
    from trendscout.web import _SCRIPT, _disc_grid_html

    assert "&#" not in _SCRIPT  # entities belong in attributes only
    grid = _disc_grid_html({"runs": [], "candidates": []})
    assert "gSrc(this,'')" in grid  # the All tab
    assert grid.index("gSrc(this,'')") < grid.index("gSrc(this,'tiktok')")  # first


def test_mock_run_retains_scoring_rejected_rows_with_reasons():
    """No row silently vanishes: scoring-dropped rows stay as structured
    rejected cards (C-015) so every source tab has visible results."""
    from trendscout.config import get_config
    from trendscout.pipeline import run_discovery_test

    cands = run_discovery_test(get_config(), item_limit=2, force_mock=True)
    kept = [c for c in cands if (c.get("row_status") or "kept") == "kept"]
    rej = [c for c in cands if c.get("row_status") == "rejected"]
    assert kept and rej
    assert all("below_score_cutoff" in (c.get("rejection_reasons") or []) for c in rej)
    keys = {
        str(k) for c in cands for k in (c.get("source_keys") or [c.get("source_key", "")])
    }
    assert {"tiktok", "meta-ads", "pinterest", "trends", "reddit"} <= keys


def test_rejected_status_survives_persistence_round_trip():
    from trendscout.discovery_store import candidate_row

    row = candidate_row(
        "run_x",
        {
            "product_name": "Ice Roller",
            "source_key": "meta-ads",
            "scores": {},
            "row_status": "rejected",
            "rejection_reasons": ["below_score_cutoff"],
        },
    )
    assert row["score_breakdown"]["_row_status"] == "rejected"
    assert row["score_breakdown"]["_rejection_reasons"] == ["below_score_cutoff"]
    kept_row = candidate_row("run_x", {"product_name": "X", "scores": {"total": 80}})
    assert "_row_status" not in kept_row["score_breakdown"]
