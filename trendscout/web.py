"""Server-side web layer for Vercel: PIN-gated dashboard + run trigger.

Security model (all enforcement is server-side):
  * NOTHING is visible before login: an unauthenticated GET renders only the
    password form — no dashboard, no data, no buttons.
  * Every action endpoint (/api/run, /api/state, /api/sync) re-checks the
    session cookie on EVERY request and returns 401 otherwise. Hiding the
    button is cosmetic; this is the real gate.
  * The session cookie is HMAC-signed with APP_PASSWORD and expires; passwords
    are compared with hmac.compare_digest (constant time).
  * Login is brute-force protected SERVER-SIDE: a global failed-attempt
    counter (keyed to nobody — deliberately NOT per-IP, so rotating IPs or
    headers cannot bypass it) locks the endpoint after LOGIN_MAX_ATTEMPTS
    failures for LOGIN_LOCKOUT_MINUTES, and every failed attempt is delayed
    by LOGIN_FAIL_DELAY_S first.
  * Session lifetime is SESSION_TTL_DAYS (default 7 days); after expiry the
    PIN must be re-entered.
  * Secrets are read from environment variables only, exclusively in this
    server layer — the page's small JS calls same-origin endpoints and never
    sees a credential.
  * If APP_PASSWORD is not configured the app refuses to serve (503), so an
    unconfigured deployment can never be an open one.
"""

from __future__ import annotations

import hashlib
import hmac
import html
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs

from .redaction import redact_secrets

COOKIE_NAME = "ts_session"
SESSION_TTL_DAYS_DEFAULT = 7.0


def session_ttl_s() -> int:
    """Session lifetime in seconds (SESSION_TTL_DAYS env, default 7 days)."""
    try:
        days = float(os.environ.get("SESSION_TTL_DAYS", SESSION_TTL_DAYS_DEFAULT))
    except (TypeError, ValueError):
        days = SESSION_TTL_DAYS_DEFAULT
    return max(60, int(days * 86400))


def _login_policy() -> tuple[int, int, float]:
    """(max_attempts, lockout_minutes, per-failure delay seconds) from env."""

    def _num(name: str, default, cast):
        try:
            return cast(os.environ.get(name, default))
        except (TypeError, ValueError):
            return cast(default)

    return (
        max(1, _num("LOGIN_MAX_ATTEMPTS", "5", int)),
        max(1, _num("LOGIN_LOCKOUT_MINUTES", "15", int)),
        max(0.0, _num("LOGIN_FAIL_DELAY_S", "1", float)),
    )

# ── session cookies ─────────────────────────────────────────────────────────


def sign_session(secret: str, exp: int) -> str:
    sig = hmac.new(secret.encode(), f"ts:{exp}".encode(), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def verify_session(secret: str, cookie: str | None) -> bool:
    if not secret or not cookie or "." not in cookie:
        return False
    exp_s, sig = cookie.split(".", 1)
    if not exp_s.isdigit():
        return False
    exp = int(exp_s)
    if exp < int(time.time()):
        return False
    want = hmac.new(secret.encode(), f"ts:{exp}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, want)


def _cookie(headers: dict, name: str) -> str | None:
    h = {k.lower(): v for k, v in (headers or {}).items()}
    for part in (h.get("cookie") or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == name:
            return v
    return None


def check_auth(headers: dict, secret: str) -> bool:
    return verify_session(secret, _cookie(headers, COOKIE_NAME))


# ── response helpers ────────────────────────────────────────────────────────

_SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


def _html_headers() -> dict:
    return {"Content-Type": "text/html; charset=utf-8", **_SECURITY_HEADERS}


def _json_headers() -> dict:
    return {"Content-Type": "application/json; charset=utf-8", **_SECURITY_HEADERS}


# ── HTML (server-rendered; the only script calls same-origin endpoints) ─────

_STYLE = (
    "body{font-family:system-ui,sans-serif;margin:0;background:#0f1115;color:#e8eaed}"
    ".wrap{max-width:860px;margin:0 auto;padding:16px}"
    "h1{font-size:1.3rem}h2{font-size:1.05rem}"
    "button,a.btn{display:inline-block;background:#2563eb;color:#fff;border:0;"
    "padding:12px 18px;border-radius:10px;font-size:1rem;text-decoration:none;"
    "margin:4px 4px 4px 0;cursor:pointer}"
    "button.sec{background:#374151}button.warn{background:#b45309}"
    "input[type=password]{width:100%;padding:12px;font-size:1.1rem;border-radius:8px;"
    "border:1px solid #4b5563;background:#111827;color:#e8eaed}"
    "table{width:100%;border-collapse:collapse;font-size:.85rem}"
    "th,td{text-align:left;padding:8px 6px;border-bottom:1px solid #262b33;vertical-align:top}"
    ".card{background:#161a21;border-radius:12px;padding:14px;margin:12px 0}"
    ".muted{color:#9aa3af;font-size:.85rem}a{color:#7dd3fc}"
)

# Deliberately minimal JS: it only POSTs to same-origin endpoints that
# enforce the session server-side. No secrets, no tokens, no credentials.
_SCRIPT = (
    "async function post(u){const r=await fetch(u,{method:'POST'});"
    "if(r.status===401){location.href='/';return}location.reload()}"
)


def _page(title: str, body: str) -> str:
    return (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        f"<title>{title}</title><style>{_STYLE}</style></head>"
        f"<body><div class=wrap>{body}</div><script>{_SCRIPT}</script></body></html>"
    )


def login_html(error: str | None = None) -> str:
    err = f"<p style='color:#f87171'>{html.escape(error)}</p>" if error else ""
    body = (
        "<h1>TrendScout</h1>"
        "<div class=card><h2>Sign in</h2>"
        f"{err}"
        "<form method=post action=/api/login>"
        "<input type=password name=password placeholder='Password / PIN' autofocus required>"
        "<p><button type=submit>Unlock dashboard</button></p>"
        "</form>"
        "<p class=muted>Nothing is visible until you sign in. The password is checked "
        "server-side.</p></div>"
    )
    return _page("TrendScout — Sign in", body)


def setup_html() -> str:
    body = (
        "<h1>TrendScout — setup required</h1>"
        "<div class=card><p><b>APP_PASSWORD is not configured.</b> This deployment "
        "refuses to serve until a password is set, so it can never be left open.</p>"
        "<p>Add <code>APP_PASSWORD</code> in Vercel → Settings → Environment "
        "Variables, then redeploy.</p></div>"
    )
    return _page("TrendScout — setup required", body)


def dashboard_html(rows: list, notice: str | None = None) -> str:
    esc = html.escape
    note = f"<p class=muted>{esc(notice)}</p>" if notice else ""
    cards = []
    for r in rows:
        proofs = []
        for link in (r.get("proof_links") or "").split(" | "):
            link = link.strip()
            if not link:
                continue
            label, _, url = link.partition(": ")
            proofs.append(f"<a href='{esc(url)}' target=_blank rel=noopener>{esc(label)}</a>")
        sups = []
        for n in (1, 2, 3):
            link = r.get(f"supplier_{n}_link", "")
            if not link:
                continue
            sups.append(
                f"<div><a href='{esc(link)}' target=_blank rel=noopener>"
                f"{esc(r.get(f'supplier_{n}_name', ''))}</a> — "
                f"{esc(str(r.get(f'supplier_{n}_price', '')))} "
                f"{esc(r.get(f'supplier_{n}_currency', ''))} "
                f"(≈$ {esc(str(r.get(f'supplier_{n}_price_usd', '') or '?'))}) · "
                f"MOQ {esc(str(r.get(f'supplier_{n}_moq', '')))} · "
                f"{esc(r.get(f'supplier_{n}_shipping', ''))}</div>"
            )
        cards.append(
            "<div class=card>"
            f"<h2>{esc(r.get('product_name', ''))} "
            f"<span class=muted>score {esc(str(r.get('score', '')))}</span></h2>"
            f"<div class=muted>{esc(r.get('platforms', ''))}</div>"
            f"<p>Proof: {' · '.join(proofs) if proofs else '<span class=muted>none</span>'}</p>"
            f"<div>{''.join(sups) if sups else '<span class=muted>no suppliers yet</span>'}</div>"
            f"<p class=muted>{esc(r.get('Approve/Reject', ''))}"
            f"{' · ' + esc(r.get('Import_Status', '')) if r.get('Import_Status') else ''}</p>"
            "</div>"
        )
    body = (
        "<h1>TrendScout <span class=muted>research console</span></h1>"
        f"{note}"
        "<p><button onclick=\"post('/api/run')\">▶ Run Research</button>"
        "<button class=warn onclick=\"post('/api/sync')\">✔ Sync approvals</button>"
        "<button class=sec onclick=\"post('/api/logout')\">Log out</button></p>"
        + (
            "".join(cards)
            if cards
            else "<div class=card><p class=muted>No results yet — tap <b>Run Research</b>.</p></div>"
        )
    )
    return _page("TrendScout — Dashboard", body)


# ── default actions (lazy imports keep this module light for tests) ─────────


def _default_runner() -> list:
    from .config import get_config
    from .pipeline import run_pipeline
    from .sheets import build_writer

    cfg = get_config()
    writer = build_writer(cfg)
    _target, rows = run_pipeline(cfg, writer=writer)
    _save_state(cfg, rows)
    return rows


def _default_syncer() -> list:
    from .config import get_config
    from .stage4_review import sync_approvals

    return sync_approvals(get_config())


def _default_state_reader() -> list:
    from .config import get_config

    return _load_state(get_config())


def _save_state(cfg, rows: list) -> None:
    os.makedirs(cfg.data_dir, exist_ok=True)
    with open(os.path.join(cfg.data_dir, "web_state.json"), "w") as f:
        json.dump(rows, f)


def _load_state(cfg) -> list:
    try:
        with open(os.path.join(cfg.data_dir, "web_state.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


# ── login brute-force state (server-side, GLOBAL counter — never per-IP, so
#    changing IP / X-Forwarded-For / any header cannot bypass the lockout) ──


def _load_login_state(data_dir: str) -> dict:
    try:
        with open(os.path.join(data_dir, "login_state.json")) as f:
            st = json.load(f)
        return {"fails": int(st.get("fails", 0)), "locked_until": float(st.get("locked_until", 0))}
    except (OSError, ValueError, TypeError):
        return {"fails": 0, "locked_until": 0.0}


def _save_login_state(data_dir: str, st: dict) -> None:
    import tempfile

    os.makedirs(data_dir, exist_ok=True)
    path = os.path.join(data_dir, "login_state.json")
    fd, tmp = tempfile.mkstemp(dir=data_dir, suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        json.dump({"fails": int(st.get("fails", 0)), "locked_until": float(st.get("locked_until", 0))}, f)
    os.replace(tmp, path)


# ── request dispatcher (pure function; the Vercel handler is a thin shim) ───


def _safe_500(err: Exception) -> tuple[int, dict, str]:
    """Error response that can never leak a secret.

    The full traceback goes to server logs only (Vercel function logs —
    dashboard access required), already redacted; the client gets the
    redacted message so useful diagnostics survive but no credential,
    webhook URL, or key ever does.
    """
    import traceback

    print(redact_secrets(traceback.format_exc()), file=sys.stderr)
    return 500, _json_headers(), json.dumps({"ok": False, "error": redact_secrets(str(err))})


def handle(
    method: str,
    route: str,
    headers: dict,
    body: bytes = b"",
    *,
    secret: str | None = None,
    runner=None,
    syncer=None,
    state_reader=None,
    data_dir: str | None = None,
) -> tuple[int, dict, str]:
    secret = os.environ.get("APP_PASSWORD", "") if secret is None else (secret or "")

    if not secret:
        return 503, _html_headers(), setup_html()

    if route == "login" and method == "POST":
        if data_dir is None:
            from .config import get_config

            data_dir = get_config().data_dir
        max_attempts, lock_minutes, fail_delay = _login_policy()
        now = time.time()
        st = _load_login_state(data_dir)

        # 1) locked? refuse EVERYTHING (even the right PIN) until it expires.
        if st["locked_until"] > now:
            wait_s = int(st["locked_until"] - now) + 1
            return (
                429,
                {**_html_headers(), "Retry-After": str(wait_s)},
                login_html(f"Too many attempts — locked for {(wait_s + 59) // 60} minute(s)"),
            )
        # 2) previous lock expired: counter starts fresh.
        if st["fails"] >= max_attempts:
            st = {"fails": 0, "locked_until": 0.0}

        form = parse_qs((body or b"").decode("utf-8", "replace"))
        pw = (form.get("password") or [""])[0]
        if pw and hmac.compare_digest(pw, secret):
            _save_login_state(data_dir, {"fails": 0, "locked_until": 0.0})
            ttl = session_ttl_s()
            cookie = (
                f"{COOKIE_NAME}={sign_session(secret, int(time.time()) + ttl)}; Path=/; HttpOnly; "
                f"SameSite=Lax; Max-Age={ttl}"
            )
            return 302, {"Location": "/", "Set-Cookie": cookie, **_SECURITY_HEADERS}, ""

        # 3) failed attempt: deliberate server-side delay, then count it.
        if fail_delay:
            time.sleep(fail_delay)
        st["fails"] += 1
        if st["fails"] >= max_attempts:
            st["locked_until"] = now + lock_minutes * 60
            _save_login_state(data_dir, st)
            return (
                429,
                {**_html_headers(), "Retry-After": str(lock_minutes * 60)},
                login_html(f"Too many attempts — locked for {lock_minutes} minute(s)"),
            )
        _save_login_state(data_dir, st)
        return 401, _html_headers(), login_html("Wrong password")

    if route == "logout":
        cookie = f"{COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
        return 302, {"Location": "/", "Set-Cookie": cookie, **_SECURITY_HEADERS}, ""

    if route == "page" and method == "GET":
        if check_auth(headers, secret):
            rows = (state_reader or _default_state_reader)()
            return 200, _html_headers(), dashboard_html(rows)
        return 200, _html_headers(), login_html()

    # ── every action endpoint requires a valid session (server-side gate) ──
    if not check_auth(headers, secret):
        return 401, _json_headers(), json.dumps({"error": "unauthorized"})

    if route == "run" and method == "POST":
        try:
            rows = (runner or _default_runner)()
            body = json.dumps({"ok": True, "count": len(rows), "rows": rows})
            return 200, _json_headers(), redact_secrets(body)
        except Exception as err:  # surfaced to the authenticated user only
            return _safe_500(err)

    if route == "state" and method == "GET":
        rows = (state_reader or _default_state_reader)()
        return 200, _json_headers(), redact_secrets(json.dumps({"rows": rows}))

    if route == "sync" and method == "POST":
        try:
            results = (syncer or _default_syncer)()
            body = json.dumps({"ok": True, "imported": results})
            return 200, _json_headers(), redact_secrets(body)
        except Exception as err:
            return _safe_500(err)

    return 404, _json_headers(), json.dumps({"error": "not found"})


# ── Vercel handler base (api/*.py subclasses set `route` + `methods`) ───────


class VercelHandler(BaseHTTPRequestHandler):  # pragma: no cover - exercised on Vercel only
    route: str = "page"
    methods: tuple = ("GET",)

    def _dispatch(self, method: str) -> None:
        if method not in self.methods:
            data = json.dumps({"error": "method not allowed"}).encode()
            self.send_response(405)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        status, headers, text = handle(method, self.route, dict(self.headers), body)
        data = text.encode()
        self.send_response(status)
        seen = set()
        for k, v in headers.items():
            self.send_header(k, v)
            seen.add(k.lower())
        if "content-type" not in seen:
            self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def log_message(self, *args):
        pass
