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


def test_login_wrong_password_no_cookie():
    status, headers, _ = handle("POST", "login", {}, b"password=wrong", secret=PW)
    assert status == 401
    assert "Set-Cookie" not in headers


def test_login_correct_password_sets_httponly_cookie():
    status, headers, _ = handle("POST", "login", {}, b"password=test-pin-1234", secret=PW)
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
