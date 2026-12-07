"""Web-layer security locks: the gate must be server-side and total.

Proves: nothing visible before login, every action endpoint 401s without a
valid session (so no one can burn Apify/Shopify credits unauthenticated),
cookies are signed + expiring, and an unconfigured deployment fails closed.
"""

from __future__ import annotations

import json
import time

from trendscout.web import (
    COOKIE_NAME,
    handle,
    sign_session,
    verify_session,
)

PW = "test-pin-1234"


def _authed():
    exp = int(time.time()) + 3600
    return {"Cookie": f"{COOKIE_NAME}={sign_session(PW, exp)}"}


# ── session cookies ─────────────────────────────────────────────────────────


def test_cookie_roundtrip():
    exp = int(time.time()) + 60
    assert verify_session(PW, sign_session(PW, exp))


def test_cookie_tamper_rejected():
    exp = int(time.time()) + 60
    cookie = sign_session(PW, exp)
    assert not verify_session(PW, cookie[:-1] + ("0" if cookie[-1] != "0" else "1"))
    assert not verify_session("other-secret", cookie)


def test_cookie_expiry_rejected():
    exp = int(time.time()) - 1
    assert not verify_session(PW, sign_session(PW, exp))


# ── fail-closed when unconfigured ───────────────────────────────────────────


def test_no_password_app_refuses_to_serve():
    status, _h, body = handle("GET", "page", {}, secret="")
    assert status == 503
    assert "APP_PASSWORD" in body


# ── page gate: nothing visible before login ─────────────────────────────────


def test_unauthenticated_page_shows_only_login_form():
    status, _h, body = handle("GET", "page", {}, secret=PW)
    assert status == 200
    assert "Sign in" in body and "password" in body
    # the dashboard surface must NOT be in the payload at all
    assert "Run Research" not in body
    assert "Sync approvals" not in body
    assert "product_name" not in body and "supplier" not in body.lower().replace("suppliers yet", "")


def test_authenticated_page_shows_dashboard_with_buttons():
    ran = []
    status, _h, body = handle(
        "GET", "page", _authed(), secret=PW,
        state_reader=lambda: [{"product_name": "LED Lamp", "score": 0.9, "platforms": "TikTok",
                               "proof_links": "TikTok: https://www.tiktok.com/@x/video/1",
                               "Approve/Reject": "Pending", "Import_Status": ""}],
    )
    assert status == 200
    assert "Run Research" in body and "LED Lamp" in body
    assert "https://www.tiktok.com/@x/video/1" in body  # clickable proof


# ── action endpoints: auth is enforced server-side, not by hiding buttons ───


def test_run_rejects_unauthenticated_and_never_runs():
    ran = []
    status, _h, body = handle("POST", "run", {}, secret=PW, runner=lambda: ran.append(1) or [])
    assert status == 401
    assert ran == []  # pipeline NEVER started — no credits consumed
    assert json.loads(body)["error"] == "unauthorized"


def test_state_and_sync_reject_unauthenticated():
    assert handle("GET", "state", {}, secret=PW)[0] == 401
    assert handle("POST", "sync", {}, secret=PW)[0] == 401


def test_run_with_session_calls_runner():
    status, _h, body = handle(
        "POST", "run", _authed(), secret=PW,
        runner=lambda: [{"product_name": "x"}],
    )
    assert status == 200
    assert json.loads(body) == {"ok": True, "count": 1, "rows": [{"product_name": "x"}]}


def test_forged_cookie_cannot_run():
    forged = {"Cookie": f"{COOKIE_NAME}=9999999999.deadbeef"}
    assert handle("POST", "run", forged, secret=PW, runner=lambda: [])[0] == 401


# ── login / logout ──────────────────────────────────────────────────────────


def _no_delay(monkeypatch):
    monkeypatch.setenv("LOGIN_FAIL_DELAY_S", "0")


def test_login_wrong_password_no_cookie(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    status, headers, _ = handle(
        "POST", "login", {}, b"password=wrong", secret=PW, data_dir=str(tmp_path)
    )
    assert status == 401
    assert "Set-Cookie" not in headers


def test_login_correct_password_sets_httponly_cookie(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    status, headers, _ = handle(
        "POST", "login", {}, b"password=test-pin-1234", secret=PW, data_dir=str(tmp_path)
    )
    assert status == 302
    cookie = headers.get("Set-Cookie", "")
    assert COOKIE_NAME in cookie and "HttpOnly" in cookie and "SameSite=Lax" in cookie
    # the issued cookie is valid
    value = cookie.split(f"{COOKIE_NAME}=", 1)[1].split(";", 1)[0]
    assert verify_session(PW, value)


def test_logout_clears_cookie():
    status, headers, _ = handle("POST", "logout", _authed(), secret=PW)
    assert status == 302
    assert "Max-Age=0" in headers.get("Set-Cookie", "")


# ── brute-force protection (server-side, GLOBAL counter — not per-IP) ──────


def _login(pw: str, data_dir, headers=None):
    body = f"password={pw}".encode()
    return handle("POST", "login", headers or {}, body, secret=PW, data_dir=str(data_dir))


def test_five_failures_lock_login_and_correct_pin_also_refused(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    monkeypatch.setenv("LOGIN_MAX_ATTEMPTS", "5")
    monkeypatch.setenv("LOGIN_LOCKOUT_MINUTES", "15")
    for i in range(4):
        assert _login(f"wrong-{i}", tmp_path)[0] == 401
    status, headers, body = _login("wrong-5", tmp_path)
    assert status == 429
    assert "Retry-After" in headers and "15 minute" in body
    # even the CORRECT PIN is refused while locked — no bypass
    assert _login(PW, tmp_path)[0] == 429


def test_lockout_counter_is_global_not_per_ip_or_header(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    monkeypatch.setenv("LOGIN_MAX_ATTEMPTS", "5")
    for i in range(4):
        assert (
            _login(f"wrong-{i}", tmp_path, headers={"X-Forwarded-For": f"10.0.0.{i}"})[0]
            == 401
        )
    # rotating IP / spoofed headers does NOT reset the counter
    status, _, _ = _login("wrong-5", tmp_path, headers={"X-Forwarded-For": "203.0.113.7"})
    assert status == 429


def test_lockout_expires_and_success_resets_counter(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    monkeypatch.setenv("LOGIN_MAX_ATTEMPTS", "5")
    monkeypatch.setenv("LOGIN_LOCKOUT_MINUTES", "15")
    for i in range(5):
        _login(f"wrong-{i}", tmp_path)
    st_path = tmp_path / "login_state.json"
    st = json.loads(st_path.read_text())
    st["locked_until"] = time.time() - 1  # simulate the window passing
    st_path.write_text(json.dumps(st))
    status, _, _ = _login(PW, tmp_path)
    assert status == 302
    st = json.loads(st_path.read_text())
    assert st["fails"] == 0 and st["locked_until"] == 0.0


def test_success_resets_failed_attempt_counter(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    monkeypatch.setenv("LOGIN_MAX_ATTEMPTS", "5")
    for _ in range(2):
        assert _login("wrong", tmp_path)[0] == 401
    assert _login(PW, tmp_path)[0] == 302
    # counter was reset: two more failures are 401s, not a lockout
    for _ in range(2):
        assert _login("wrong", tmp_path)[0] == 401


def test_failed_attempt_delay_is_enforced_server_side(tmp_path, monkeypatch):
    slept: list = []
    monkeypatch.setenv("LOGIN_FAIL_DELAY_S", "2.5")
    monkeypatch.setattr(time, "sleep", lambda s: slept.append(s))
    assert _login("wrong", tmp_path)[0] == 401
    assert slept == [2.5]
    # a successful login never pays the delay
    slept.clear()
    assert _login(PW, tmp_path)[0] == 302
    assert slept == []


# ── session lifetime (SESSION_TTL_DAYS, default 7 days) ─────────────────────


def test_session_ttl_defaults_to_seven_days(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    monkeypatch.delenv("SESSION_TTL_DAYS", raising=False)
    status, headers, _ = handle(
        "POST", "login", {}, b"password=test-pin-1234", secret=PW, data_dir=str(tmp_path)
    )
    assert status == 302
    assert "Max-Age=604800" in headers.get("Set-Cookie", "")


def test_session_ttl_env_configurable(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    monkeypatch.setenv("SESSION_TTL_DAYS", "0.5")  # 12 hours
    status, headers, _ = handle(
        "POST", "login", {}, b"password=test-pin-1234", secret=PW, data_dir=str(tmp_path)
    )
    assert status == 302
    assert "Max-Age=43200" in headers.get("Set-Cookie", "")


# ── secrets must never surface in responses or logs ────────────────────────


def test_error_response_redacts_secrets(monkeypatch, tmp_path):
    monkeypatch.setenv("APIFY_TOKEN", "secret-apify-token-123")
    monkeypatch.setenv("AUTODS_WEBHOOK_URL", "https://hooks.example.com/s3cr3tpath")

    def _boom():
        raise RuntimeError(
            "apify failed for secret-apify-token-123 at "
            "https://hooks.example.com/s3cr3tpath and /s3cr3tpath"
        )

    status, _h, body = handle(
        "POST", "run", _authed(), secret=PW, runner=_boom, data_dir=str(tmp_path)
    )
    assert status == 500
    assert "secret-apify-token-123" not in body
    assert "s3cr3tpath" not in body  # both the full URL and the split path form
    assert "[redacted]" in body and "apify failed" in body  # diagnostics survive


def test_sync_error_response_redacts_secrets(monkeypatch, tmp_path):
    monkeypatch.setenv("SHOPIFY_ADMIN_TOKEN", "shpat_9f8e7d6c5b4a3210")

    def _boom():
        raise RuntimeError("shopify rejected shpat_9f8e7d6c5b4a3210")

    status, _h, body = handle(
        "POST", "sync", _authed(), secret=PW, syncer=_boom, data_dir=str(tmp_path)
    )
    assert status == 500
    assert "shpat_9f8e7d6c5b4a3210" not in body
    assert "[redacted]" in body


def test_success_bodies_redact_secrets_embedded_in_fields(monkeypatch, tmp_path):
    monkeypatch.setenv("APIFY_TOKEN", "secret-apify-token-123")
    status, _h, body = handle(
        "POST", "run", _authed(), secret=PW,
        runner=lambda: [{"product_name": "x", "note": "hit secret-apify-token-123"}],
        data_dir=str(tmp_path),
    )
    assert status == 200
    assert "secret-apify-token-123" not in body


# ── full console: sources + env status + results on one page ───────────────


def _sample_row():
    return {
        "product_name": "Widget X", "score": "0.72", "platforms": "tiktok | reddit",
        "content_url": "https://www.tiktok.com/@a/video/1",
        "proof_links": "tiktok: https://www.tiktok.com/@a/video/2",
        "supplier_1_name": "StoreA", "supplier_1_link": "https://www.aliexpress.com/item/123.html",
        "supplier_1_price": "35", "supplier_1_currency": "CNY", "supplier_1_price_usd": "4.87",
        "supplier_1_moq": "1", "supplier_1_shipping": "10d", "supplier_1_rating": "4.8",
        "supplier_1_sold": "1200", "Approve/Reject": "Pending", "Import_Status": "",
        "engagement_growth_rate": "0.6", "cross_platform_mentions": "0.67",
        "google_trends_momentum": "0", "date_scored": "2026-12-06", "keyword": "widget",
        "thumbnail_image_url": "https://img.example/t.jpg",
    }


def test_dashboard_shows_full_console_panels(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    status, _h, body = handle(
        "GET", "page", _authed(), secret=PW,
        state_reader=lambda: [_sample_row()], data_dir=str(tmp_path),
    )
    assert status == 200
    for needle in (
        "Sources scanned", "Environment", "Review queue", "Items scanned",
        "Pipeline activity", "Widget X", "tiktok.com/@a/video/1",
        "tiktok.com/@a/video/2", "aliexpress.com/item/123.html",
        "StoreA", "DEMO MODE",
    ):
        assert needle in body, needle


def test_dashboard_never_shows_secret_values(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    monkeypatch.setenv("APIFY_TOKEN", "secret-apify-token-123")
    monkeypatch.setenv("GOOGLE_SHEET_ID", "sheet-abc-123")
    status, _h, body = handle(
        "GET", "page", _authed(), secret=PW, state_reader=lambda: [], data_dir=str(tmp_path)
    )
    assert status == 200
    assert "APIFY_TOKEN" in body and "value hidden" in body
    assert "secret-apify-token-123" not in body
    assert "LIVE MODE" in body
    assert "sheet-abc-123" in body  # non-secret identifier may display


def test_dashboard_empty_state_still_shows_full_console(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    status, _h, body = handle(
        "GET", "page", _authed(), secret=PW, state_reader=lambda: [], data_dir=str(tmp_path)
    )
    assert status == 200
    assert "Sources scanned" in body and "Environment" in body and "Run Research" in body
    assert "No results yet" in body


def test_run_writes_run_meta_for_activity_panel(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    handle(
        "POST", "run", _authed(), secret=PW,
        runner=lambda: [_sample_row()], data_dir=str(tmp_path),
    )
    meta = json.loads((tmp_path / "run_meta.json").read_text())
    assert meta["count"] == 1
    assert meta["platforms"].get("tiktok") == 1
    assert "aliexpress.com" in meta["supplier_domains"]


# ── on-page Approve/Reject: instant state update + sheet mirror ────────────


def test_decide_requires_auth_and_never_touches_state(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    called: list = []
    status, _h, _ = handle(
        "POST", "decide", {}, b"key=k1&decision=approved", secret=PW,
        data_dir=str(tmp_path), sheet_decider=lambda k, d: called.append((k, d)) or "synced",
    )
    assert status == 401
    assert called == []
    assert not (tmp_path / "web_state.json").exists()


def test_decide_updates_state_instantly_and_syncs_sheet(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    (tmp_path / "web_state.json").write_text(
        json.dumps([{"canonical_key": "k1", "product_name": "Widget X", "Approve/Reject": "Pending"}])
    )
    called: list = []
    status, _h, body = handle(
        "POST", "decide", _authed(), b"key=k1&decision=approved", secret=PW,
        data_dir=str(tmp_path), sheet_decider=lambda k, d: called.append((k, d)) or "synced",
    )
    assert status == 200
    resp = json.loads(body)
    assert resp["ok"] and resp["decision"] == "Approved" and resp["sheet"] == "synced"
    assert called == [("k1", "Approved")]
    rows = json.loads((tmp_path / "web_state.json").read_text())
    assert rows[0]["Approve/Reject"] == "Approved"
    # the page reflects the decision immediately
    status, _h, page = handle("GET", "page", _authed(), secret=PW, state_reader=lambda: rows, data_dir=str(tmp_path))
    assert "Widget X" in page and "Approved" in page


def test_decide_rejects_bad_decision_and_unknown_key(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    (tmp_path / "web_state.json").write_text(
        json.dumps([{"canonical_key": "k1", "Approve/Reject": "Pending"}])
    )
    assert handle("POST", "decide", _authed(), b"key=k1&decision=evil", secret=PW, data_dir=str(tmp_path))[0] == 400
    assert handle("POST", "decide", _authed(), b"key=zzz&decision=approved", secret=PW, data_dir=str(tmp_path))[0] == 404
    rows = json.loads((tmp_path / "web_state.json").read_text())
    assert rows[0]["Approve/Reject"] == "Pending"


def test_decide_sheet_failure_never_loses_the_decision(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    (tmp_path / "web_state.json").write_text(
        json.dumps([{"canonical_key": "k1", "Approve/Reject": "Pending"}])
    )

    def _boom(k, d):
        raise RuntimeError("sheet down")

    status, _h, body = handle(
        "POST", "decide", _authed(), b"key=k1&decision=rejected", secret=PW,
        data_dir=str(tmp_path), sheet_decider=_boom,
    )
    assert status == 200
    resp = json.loads(body)
    assert resp["decision"] == "Rejected" and resp["sheet"].startswith("error:")
    rows = json.loads((tmp_path / "web_state.json").read_text())
    assert rows[0]["Approve/Reject"] == "Rejected"


def test_review_cards_show_decision_buttons_with_key(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    row = _sample_row()
    row["canonical_key"] = "widget-x"
    status, _h, body = handle("GET", "page", _authed(), secret=PW, state_reader=lambda: [row], data_dir=str(tmp_path))
    assert status == 200
    assert 'data-key="widget-x"' in body
    assert "Approve" in body and "Reject" in body and "Reset" in body


# ── durability: view + decisions survive instance wipes via the review table ─


def test_page_recovers_rows_from_review_table_after_instance_wipe(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    from trendscout.sheets import CsvReviewWriter

    row = _sample_row()
    row["canonical_key"] = "widget-x"
    CsvReviewWriter(str(tmp_path / "review_queue.csv")).write_rows([row])
    assert not (tmp_path / "web_state.json").exists()  # fresh instance: local state gone
    status, _h, body = handle("GET", "page", _authed(), secret=PW, data_dir=str(tmp_path))
    assert status == 200
    assert "Widget X" in body and 'data-key="widget-x"' in body
    assert "Pipeline activity" in body  # meta synthesized from recovered rows


def test_decide_recovers_from_review_table_after_instance_wipe(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    from trendscout.sheets import CsvReviewWriter

    row = _sample_row()
    row["canonical_key"] = "widget-x"
    CsvReviewWriter(str(tmp_path / "review_queue.csv")).write_rows([row])
    called: list = []
    status, _h, body = handle(
        "POST", "decide", _authed(), b"key=widget-x&decision=approved", secret=PW,
        data_dir=str(tmp_path), sheet_decider=lambda k, d: called.append((k, d)) or "synced",
    )
    assert status == 200 and json.loads(body)["decision"] == "Approved"
    assert called == [("widget-x", "Approved")]
    rows = json.loads((tmp_path / "web_state.json").read_text())
    assert rows[0]["Approve/Reject"] == "Approved"


def test_page_prefers_local_state_over_review_table(tmp_path, monkeypatch):
    _no_delay(monkeypatch)
    from trendscout.sheets import CsvReviewWriter

    CsvReviewWriter(str(tmp_path / "review_queue.csv")).write_rows(
        [{"canonical_key": "old", "product_name": "Old Row"}]
    )
    (tmp_path / "web_state.json").write_text(
        json.dumps([{"canonical_key": "new", "product_name": "Fresh Row"}])
    )
    status, _h, body = handle("GET", "page", _authed(), secret=PW, data_dir=str(tmp_path))
    assert status == 200
    assert "Fresh Row" in body and "Old Row" not in body
