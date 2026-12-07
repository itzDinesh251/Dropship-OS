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
        disc_runner=lambda: called.append(1) or [],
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
        disc_runner=lambda: [cand],
    )
    assert status == 200
    resp = json.loads(body)
    assert resp["ok"] and resp["count"] == 1 and resp["mode"] == "DEMO"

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
