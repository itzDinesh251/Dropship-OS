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
    ".stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(118px,1fr));gap:10px;margin:14px 0}"
    ".stat{background:#161a21;border-radius:12px;padding:12px}"
    ".stat .v{font-size:1.45rem;font-weight:700}.stat .l{font-size:.68rem;"
    "text-transform:uppercase;letter-spacing:.05em;color:#9aa3af}"
    ".chip{display:inline-block;padding:2px 9px;border-radius:999px;font-size:.73rem;"
    "background:#262b33;margin:2px;white-space:nowrap}"
    ".chip.ok{background:#14532d;color:#86efac}.chip.warn{background:#713f12;color:#fcd34d}"
    ".chip.bad{background:#7f1d1d;color:#fca5a5}"
    ".bar{height:8px;background:#262b33;border-radius:99px;overflow:hidden;max-width:170px;margin:6px 0}"
    ".bar>i{display:block;height:100%;background:linear-gradient(90deg,#34d399,#a3e635)}"
    ".dot{margin-right:4px}.dot.on{color:#4ade80}.dot.off{color:#6b7280}"
    ".dgrid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}"
    "@media(max-width:760px){.dgrid{grid-template-columns:1fr}}"
    ".tabs{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0}"
    ".tab{padding:4px 13px;border-radius:999px;border:1px solid #3a3f5c;background:#1b1e30;"
    "color:#cdd;cursor:pointer;font-size:.8rem}"
    ".tab.on{background:#2b3157;color:#fff;border-color:#556}"
    ".day{margin:12px 0;border:1px solid #2a2e4a;border-radius:12px;padding:6px 12px}"
    ".day>summary{cursor:pointer;font-weight:600;padding:6px 0}"
    ".navrow{margin:2px 0 10px}.navrow a{margin-right:10px;color:#a5b4fc;text-decoration:none}.navrow a.on{color:#fff;font-weight:700}.report{margin:6px 0}.rungroup{margin:10px 0}"
    ".gthumb{width:100%;height:150px;object-fit:cover;border-radius:10px;background:#23263a;margin-bottom:6px}"
    ".thumb{width:74px;height:74px;object-fit:cover;border-radius:10px;float:left;"
    "margin:0 12px 8px 0;background:#262b33}"
    ".pf{display:flex;gap:14px;flex-wrap:wrap;align-items:flex-start}"
    ".sup{padding:5px 0;border-top:1px solid #232833;font-size:.85rem}"
    ".acts{margin-top:10px}button.ok{background:#15803d}button.bad{background:#b91c1c}"
    "button.disc{background:#6d28d9}"
    ".flash{background:#7f1d1d;color:#fecaca;padding:12px 16px;border-radius:10px;"
    "margin:10px 0;font-size:.95rem}"
)

# Deliberately minimal JS: it only POSTs to same-origin endpoints that
# enforce the session server-side. No secrets, no tokens, no credentials.
_SCRIPT = (
    "function flash(m){const d=document.createElement('div');d.className='flash';"
    "d.textContent=m;document.body.prepend(d);setTimeout(()=>d.remove(),15000)}"
    "async function post(u,btn){if(btn){btn.disabled=true;btn.dataset.t=btn.textContent;"
    "btn.textContent='⏳ Running…'}const r=await fetch(u,{method:'POST'});"
    "if(r.status===401){location.href='/';return}"
    "if(btn){btn.disabled=false;btn.textContent=btn.dataset.t}"
    "if(!r.ok){let m='Request failed (HTTP '+r.status+')';"
    "try{const j=await r.json();if(j&&(j.error||j.detail)){m=j.error||j.detail}}catch(e){}"
    "flash(m);return}location.reload()}"
    "async function decide(k,d){const r=await fetch('/api/decide',{method:'POST',"
    "headers:{'Content-Type':'application/x-www-form-urlencoded'},"
    "body:'key='+encodeURIComponent(k)+'&decision='+encodeURIComponent(d)});"
    "if(r.status===401){location.href='/';return}"
    "if(!r.ok){flash('Decision failed (HTTP '+r.status+')');return}location.reload()}"
    "async function discTest(btn,mock){const sel=document.getElementById('discLimit');"
    "const lim=sel&&sel.value?sel.value:'2';"
    "if(btn){btn.disabled=true;"
    "btn.textContent='⏳ Running discovery test… (live mode: 1–2 min)'}"
    "const r=await fetch('/api/disc_test',{method:'POST',"
    "headers:{'Content-Type':'application/x-www-form-urlencoded'},"
    "body:'limit='+encodeURIComponent(lim)+(mock?'&mock=1':'')});"
    "if(r.status===401){location.href='/';return}"
    "if(btn){btn.disabled=false;btn.textContent='🧪 Discovery-only test'}"
    "if(!r.ok){let m='Discovery test failed (HTTP '+r.status+')';"
    "try{const j=await r.json();if(j&&j.error){m=j.error}}catch(e){}flash(m);return}"
    "try{const j=await r.json();const d=document.getElementById('discpanel');"
    "if(d&&j&&j.panel_html){d.innerHTML=j.panel_html;"
    "d.scrollIntoView({behavior:'smooth',block:'start'})}else{location.reload()}}"
    "catch(e){location.reload()}}"
    'function gSrc(btn,src){pick(btn);window.__gsrc=src;gFilter();}'
    'function gFilter(){const sel=document.getElementById("gRun");const run=sel?sel.value:"";'
    'const src=window.__gsrc||"";const rep=src==="report";'
    'document.querySelectorAll("#discGrid .gcard").forEach(el=>{el.hidden=rep||!!(run&&el.dataset.run!==run)||(!!src&&el.dataset.source!==src);});'
    'document.querySelectorAll("#discGrid [data-role=report]").forEach(el=>{el.hidden=!rep||!!(run&&el.dataset.run!==run);});'
    'document.querySelectorAll("#discGrid .rungroup").forEach(g=>{g.hidden=!Array.from(g.querySelectorAll(".gcard,[data-role=report]")).some(el=>!el.hidden);});'
    'document.querySelectorAll("#discGrid details.day").forEach(d=>{d.hidden=!Array.from(d.querySelectorAll(".gcard,[data-role=report]")).some(el=>!el.hidden);});}'
    'function pSrc(btn,src){pick(btn);const rep=src==="report";'
    'const gr=document.getElementById("discPanelGrid"),rp=document.getElementById("discPanelReport");'
    'if(rp){rp.hidden=!rep;}if(gr){gr.hidden=rep;gr.querySelectorAll(".gcard").forEach(el=>{el.hidden=!(el.dataset.source||"").includes(rep?"":src);});}}'
    'window.addEventListener(&#39;DOMContentLoaded&#39;,gFilter)'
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


# ── dashboard reports: env status, sources, stats (server-rendered) ────────

_ENV_SPECS = [
    ("Access", "APP_PASSWORD", "login PIN (also signs session cookies)"),
    ("Discovery", "APIFY_TOKEN", "Apify API token — unset means demo mode"),
    ("Discovery", "APIFY_TIKTOK_ACTOR", "TikTok actor id"),
    ("Discovery", "APIFY_META_ADS_ACTOR", "Meta / Instagram actor id"),
    ("Discovery", "APIFY_PINTEREST_ACTOR", "Pinterest actor id"),
    ("Discovery", "APIFY_REDDIT_ACTOR", "Reddit actor id"),
    ("Discovery", "APIFY_TRENDS_ACTOR", "Google Trends actor id"),
    ("Discovery", "APIFY_AMAZON_ACTOR", "Amazon demand-signal actor id"),
    ("Suppliers", "APIFY_ALIEXPRESS_REVERSE_ACTOR", "AliExpress reverse-image actor"),
    ("Suppliers", "CJ_API_KEY", "CJdropshipping API key"),
    ("Suppliers", "SPOCKET_API_KEY", "Spocket API key"),
    ("Suppliers", "ZENDROP_API_KEY", "Zendrop API key"),
    ("Sheet", "GOOGLE_SERVICE_ACCOUNT_JSON", "service-account key (JSON)"),
    ("Sheet", "GOOGLE_SERVICE_ACCOUNT_FILE", "service-account key (file)"),
    ("Sheet", "GOOGLE_SHEET_ID", "review spreadsheet id"),
    ("Sheet", "REVIEW_WORKSHEET", "worksheet name"),
    ("Import", "SHOPIFY_STORE_DOMAIN", "Shopify store domain"),
    ("Import", "SHOPIFY_ADMIN_TOKEN", "Shopify Admin API token"),
    ("Import", "AUTODS_WEBHOOK_URL", "AutoDS webhook"),
    ("Import", "DSERS_WEBHOOK_URL", "DSers webhook"),
    ("Tuning", "SCORE_THRESHOLD", "min score to enter review queue"),
    ("Tuning", "TOP_N_PER_WEEK", "max rows per run"),
    ("Tuning", "SESSION_TTL_DAYS", "session lifetime (days)"),
    ("Tuning", "LOGIN_MAX_ATTEMPTS", "failed logins before lockout"),
    ("Tuning", "LOGIN_LOCKOUT_MINUTES", "lockout duration (minutes)"),
    ("Tuning", "LOGIN_FAIL_DELAY_S", "delay per failed login (seconds)"),
]


def _is_secret(name: str) -> bool:
    from .redaction import _SENSITIVE_NAME_RE

    return name == "APP_PASSWORD" or bool(_SENSITIVE_NAME_RE.search(name))


def _env_rows_html() -> str:
    out = []
    for group, name, desc in _ENV_SPECS:
        val = os.environ.get(name)
        if not val:
            shown = "<span class='dot off'>&#9675;</span> not set"
        elif _is_secret(name):
            shown = "<span class='dot on'>&#9679;</span> set &mdash; value hidden"
        else:
            shown = f"<span class='dot on'>&#9679;</span> {html.escape(str(val))}"
        out.append(
            f"<tr><td class=muted>{html.escape(group)}</td><td><b>{html.escape(name)}</b>"
            f"<div class=muted>{html.escape(desc)}</div></td><td>{shown}</td></tr>"
        )
    return "".join(out)


_SOURCE_SPECS = [
    ("TikTok", "discovery", "Apify &middot; APIFY_TIKTOK_ACTOR", "APIFY_TIKTOK_ACTOR", ("tiktok",)),
    ("Instagram / Meta", "discovery", "Apify &middot; APIFY_META_ADS_ACTOR", "APIFY_META_ADS_ACTOR", ("instagram", "meta")),
    ("Pinterest", "discovery", "Apify &middot; APIFY_PINTEREST_ACTOR", "APIFY_PINTEREST_ACTOR", ("pinterest",)),
    ("Reddit", "discovery", "Apify &middot; APIFY_REDDIT_ACTOR", "APIFY_REDDIT_ACTOR", ("reddit",)),
    ("Google Trends", "discovery", "Apify &middot; APIFY_TRENDS_ACTOR", "APIFY_TRENDS_ACTOR", ("trends", "google")),
    ("Amazon (demand)", "discovery", "Apify &middot; APIFY_AMAZON_ACTOR", "APIFY_AMAZON_ACTOR", ("amazon",)),
    ("AliExpress", "sourcing", "reverse-image &middot; APIFY_ALIEXPRESS_REVERSE_ACTOR", "APIFY_ALIEXPRESS_REVERSE_ACTOR", ("aliexpress", "1688")),
    ("CJdropshipping", "sourcing", "CJ API &middot; CJ_API_KEY", "CJ_API_KEY", ("cjdropshipping",)),
    ("Spocket", "sourcing", "Spocket API &middot; SPOCKET_API_KEY", "SPOCKET_API_KEY", ("spocket",)),
    ("Zendrop", "sourcing", "Zendrop API &middot; ZENDROP_API_KEY", "ZENDROP_API_KEY", ("zendrop",)),
]


def _sources_rows_html(rows: list) -> str:
    from urllib.parse import urlparse

    doms = []
    for r in rows:
        for n in (1, 2, 3):
            netloc = urlparse(str(r.get(f"supplier_{n}_link", "") or "")).netloc.lower()
            if netloc:
                doms.append(netloc.replace("www.", ""))
    out = []
    for label, kind, tool, env_name, keys in _SOURCE_SPECS:
        if kind == "discovery":
            found = sum(1 for r in rows if any(k in str(r.get("platforms", "")).lower() for k in keys))
        else:
            found = sum(1 for d in doms if any(k in d for k in keys))
        if os.environ.get(env_name):
            state = "<span class='chip ok'>configured</span>"
        elif "ACTOR" in env_name:
            state = "<span class='chip ok'>default actor</span>"
        else:
            state = "<span class='chip'>not configured</span>"
        out.append(
            f"<tr><td><b>{html.escape(label)}</b><div class=muted>{html.escape(kind)}</div></td>"
            f"<td class=muted>{tool}</td><td>{state}</td><td>{found} found</td></tr>"
        )
    return "".join(out)


def _stats_cards(rows: list, meta: dict) -> str:
    def fnum(x):
        try:
            return float(x or 0)
        except (TypeError, ValueError):
            return 0.0

    total = len(rows)
    pending = sum(
        1 for r in rows if str(r.get("Approve/Reject", "Pending")).strip().lower() in ("", "pending")
    )
    approved = sum(1 for r in rows if str(r.get("Approve/Reject", "")).strip().lower() == "approved")
    rejected = total - pending - approved
    avg = round(sum(fnum(r.get("score")) for r in rows) / total, 3) if total else 0.0
    scanned = meta.get("count", total)
    items = [
        ("Items scanned", scanned),
        ("Candidates", total),
        ("Pending", pending),
        ("Approved", approved),
        ("Rejected", rejected),
        ("Avg score", avg),
    ]
    return "".join(
        f"<div class=stat><div class=l>{html.escape(str(l))}</div>"
        f"<div class=v>{html.escape(str(v))}</div></div>"
        for l, v in items
    )


def _activity_html(rows: list, meta: dict) -> str:
    when = meta.get("finished_at") or "no runs recorded yet"
    plats = meta.get("platforms") or {}
    doms = meta.get("supplier_domains") or {}
    plat_txt = ", ".join(f"{k} x{v}" for k, v in sorted(plats.items(), key=lambda kv: -kv[1])) or "—"
    dom_txt = ", ".join(f"{k} x{v}" for k, v in sorted(doms.items(), key=lambda kv: -kv[1])) or "—"
    mode_chip = (
        "<span class='chip ok'>LIVE MODE</span>"
        if os.environ.get("APIFY_TOKEN")
        else "<span class='chip warn'>DEMO MODE — APIFY_TOKEN not set</span>"
    )
    return (
        "<div class=card><h2>&#9889; Pipeline activity</h2><table>"
        f"<tr><td>Last run</td><td>{html.escape(str(when))}</td></tr>"
        f"<tr><td>Rows in last run</td><td>{html.escape(str(meta.get('count', len(rows))))}</td></tr>"
        f"<tr><td>Platforms seen</td><td>{html.escape(plat_txt)}</td></tr>"
        f"<tr><td>Supplier domains</td><td>{html.escape(dom_txt)}</td></tr>"
        f"<tr><td>Mode</td><td>{mode_chip}</td></tr>"
        "</table></div>"
    )


def _decision_acts(r: dict, status: str) -> str:
    esc = html.escape
    key = esc(str(r.get("canonical_key", "")), quote=True)
    cur = status.strip().lower()

    def btn(decision: str, label: str, cls: str) -> str:
        disabled = " disabled" if cur == decision else ""
        return (
            f"<button class='{cls}' data-key=\"{key}\" data-decision='{decision}'"
            f" onclick=\"decide(this.dataset.key,this.dataset.decision)\"{disabled}>{label}</button>"
        )

    return (
        "<div class=acts>"
        + btn("approved", "&#9989; Approve", "ok")
        + btn("rejected", "&#10060; Reject", "bad")
        + btn("pending", "&#8634; Reset", "sec")
        + "</div>"
    )


def _review_cards(rows: list) -> str:
    esc = html.escape
    cards = []
    for r in rows:
        score = r.get("score", "")
        try:
            pct = max(0, min(100, int(float(score) * 100)))
        except (TypeError, ValueError):
            pct = 0
        status = str(r.get("Approve/Reject", "Pending") or "Pending").strip()
        s_low = status.lower()
        chip_cls = "ok" if s_low == "approved" else ("bad" if s_low == "rejected" else "warn")
        plats = " ".join(
            f"<span class=chip>{esc(p.strip())}</span>"
            for p in str(r.get("platforms", "")).replace("|", ",").split(",")
            if p.strip()
        )
        proofs = []
        main_url = str(r.get("content_url", "") or "").strip()
        if main_url:
            proofs.append(f"<a href='{esc(main_url)}' target=_blank rel=noopener>&#9654; source content</a>")
        for link in (r.get("proof_links") or "").split(" | "):
            link = link.strip()
            if not link:
                continue
            label, _, url = link.partition(": ")
            proofs.append(f"<a href='{esc(url or label)}' target=_blank rel=noopener>{esc(label)}</a>")
        sups = []
        for n in (1, 2, 3):
            link = str(r.get(f"supplier_{n}_link", "") or "")
            if not link:
                continue
            usd = r.get(f"supplier_{n}_price_usd", "")
            sups.append(
                f"<div class=sup><b>#{n}</b> <a href='{esc(link)}' target=_blank rel=noopener>"
                f"{esc(str(r.get(f'supplier_{n}_name', '') or 'supplier'))}</a> — "
                f"{esc(str(r.get(f'supplier_{n}_price', '')))} {esc(str(r.get(f'supplier_{n}_currency', '')))}"
                f" (≈ ${esc(str(usd if usd not in (None, '') else '?'))})"
                f" &middot; MOQ {esc(str(r.get(f'supplier_{n}_moq', '')))}"
                f" &middot; {esc(str(r.get(f'supplier_{n}_shipping', '')))}"
                f" &middot; &#11088; {esc(str(r.get(f'supplier_{n}_rating', '')))}"
                f" &middot; {esc(str(r.get(f'supplier_{n}_sold', '')))} sold</div>"
            )
        thumb = str(r.get("thumbnail_image_url", "") or "").strip()
        img = _thumb_html(thumb)
        imp = r.get("Import_Status", "")
        head = (
            "<div class=card>"
            f"{img}<div class=pf><div style='flex:1;min-width:220px'>"
            f"<h2>{esc(str(r.get('product_name', '')))} <span class='chip {chip_cls}'>{esc(status)}</span></h2>"
            f"<div class=bar><i style=width:{pct}%></i></div>"
            f"<div class=muted>score {esc(str(score))} &middot; growth {esc(str(r.get('engagement_growth_rate', '')))}"
            f" &middot; cross-platform {esc(str(r.get('cross_platform_mentions', '')))}"
            f" &middot; trends {esc(str(r.get('google_trends_momentum', '')))}"
            f" &middot; {esc(str(r.get('date_scored', '')))}</div>"
            f"<div>{plats} <span class=muted>{esc(str(r.get('keyword', '')))}</span></div>"
            "</div></div>"
        )
        cards.append(
            head
            + f"<p>Proof: {' &middot; '.join(proofs) if proofs else '<span class=muted>none</span>'}</p>"
            + f"<div>{''.join(sups) if sups else '<span class=muted>no suppliers attached</span>'}</div>"
            + (f"<p class=muted>Import: {esc(str(imp))}</p>" if imp else "")
            + _decision_acts(r, status)
            + "</div>"
        )
    return (
        "".join(cards)
        if cards
        else "<div class=card><p class=muted>No results yet — tap <b>Run Research</b>. "
        "The panels above show sources and configuration in the meantime.</p></div>"
    )


_PLACEHOLDER = (
    "data:image/svg+xml;utf8,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' width='800' height='200'%3E"
    "%3Crect width='800' height='200' fill='%2323263a'/%3E"
    "%3Ctext x='50%25' y='50%25' font-size='18' fill='%239aa'%3Eimage unavailable%3C/text%3E"
    "%3C/svg%3E"
)


def _thumb_html(url: str, css: str = "thumb") -> str:
    """Lazy, anti-hotlink-hardened thumbnail with placeholder fallback.

    ``referrerpolicy=no-referrer`` defeats CDN hotlink 403s (TikTok/Meta);
    ``onerror`` swaps in the placeholder for broken or expired signed URLs.
    Only the URL string is ever stored — never image bytes."""
    u = str(url or "").strip()
    if not u.startswith("http"):
        u = _PLACEHOLDER
    esc_attr = html.escape
    return (
        f"<img class={css} src='{esc_attr(u)}' alt='' loading=lazy referrerpolicy=no-referrer "
        f"onerror=\"this.onerror=null;this.src='{_PLACEHOLDER}'\">"
    )


def _fmt_n(x) -> str:
    try:
        n = float(x or 0)
    except (TypeError, ValueError):
        return "0"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(int(n))


def _save_disc_test(data_dir: str, payload: dict) -> None:
    os.makedirs(data_dir, exist_ok=True)
    with open(os.path.join(data_dir, "disc_test.json"), "w") as f:
        json.dump(payload, f)


def _load_disc_test(data_dir: str) -> dict:
    try:
        with open(os.path.join(data_dir, "disc_test.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _disc_test_html(state: dict) -> str:
    """Labeled Discovery-only test panel: candidates with platform, original-post
    link, engagement evidence, score breakdown, and LIVE/DEMO status."""
    if not state:
        return ""
    esc = html.escape
    mode = state.get("mode", "?")
    chip = (
        "<span class='chip ok'>LIVE</span>"
        if mode == "LIVE"
        else f"<span class='chip warn'>{esc(str(mode or 'DEMO'))}</span>"
    )
    rows_html = []
    panel_src_keys: list = []
    for c in state.get("candidates") or []:
        links = c.get("content_links") or []
        link_html = []
        for i, l in enumerate(links):
            url = esc(str(l.get("url", "")))
            label = "&#9654; View Post" if i == 0 else f"{esc(str(l.get('platform', '')))} post"
            link_html.append(f"<a href='{url}' target=_blank rel=noopener>{label}</a>")
        product_url = str(c.get("product_url", "") or "")
        if product_url.startswith("http"):
            link_html.append(
                f"<a href='{esc(product_url)}' target=_blank rel=noopener>&#128722; View Store</a>"
            )
        m = c.get("engagement_metrics") or {}
        s = c.get("scores") or {}
        plats = " ".join(
            f"<span class=chip>{esc(str(p))}</span>" for p in (c.get("platforms") or [])
        )
        src_tag = " ".join(str(x) for x in (c.get("source_keys") or [])) or str(
            c.get("source_platform", "")
        )
        for k in str(src_tag).replace(" ", ",").split(","):
            k = k.strip()
            if k and k not in panel_src_keys:
                panel_src_keys.append(k)
        rows_html.append(
            f"<div class='card gcard' data-source='{esc(src_tag)}'>"
            + _thumb_html(c.get("thumbnail_image_url", ""), css="gthumb")
            + f"<h2>{esc(str(c.get('product_name', '')))}</h2>"
            f"<div>{plats} <span class=muted>{esc(str(c.get('keyword', '')))}</span></div>"
            f"<div class=muted>score <b>{esc(str(s.get('total', '')))}</b>"
            f" · engagement growth {esc(str(s.get('engagement_growth_rate', '')))}"
            f" · cross-platform mentions {esc(str(s.get('cross_platform_mentions', '')))}"
            f" · Google Trends momentum {esc(str(s.get('google_trends_momentum', '')))}</div>"
            f"<div class=muted>engagement: &#128065; {esc(_fmt_n(m.get('views')))} views"
            f" · &#10084; {esc(_fmt_n(m.get('likes')))} likes"
            f" · &#128172; {esc(_fmt_n(m.get('comments')))} comments"
            f" · &#8599; {esc(_fmt_n(m.get('shares')))} shares"
            f" · &#128722; {esc(_fmt_n(m.get('sold_count')))} sold</div>"
            f"<p>Links: {' · '.join(link_html) if link_html else '<span class=muted>none</span>'}</p>"
            "</div>"
        )
    src_rows = state.get("sources") or []
    src_html = ""
    if src_rows:
        trs = []
        for s in src_rows:
            err = str(s.get("error") or "")
            st = str(s.get("status") or "")
            rej = s.get("rejection_reasons") or []
            rej_total = sum(int(x.get("count", 0)) or 0 for x in rej)

            def _rej_parts() -> str:
                return ", ".join(
                    f"{esc(str(x.get('reason', '')))} ×{esc(str(x.get('count', 0)))}"
                    for x in rej[:4]
                )

            if not st:  # states saved before Bug 3 — derive best-effort
                if err:
                    st = "failed"
                elif s.get("kept"):
                    st = "ok"
                elif s.get("raw"):
                    st = "ok_empty"
                else:
                    st = "failed"
            if st == "failed":
                status = f"<span class=chip bad>failed</span> {esc(err)}"
            elif st == "ok_empty":
                status = "<span class='chip warn'>ok · empty</span>"
                keys = ", ".join(str(k) for k in (s.get("sample_keys") or [])[:12])
                note = f"— all {esc(str(s.get('raw', 0)))} rows rejected"
                if rej:
                    note += f": {_rej_parts()}"
                if keys:
                    note += f" — first item keys: {esc(keys)}"
                status += f" <span class=muted>{note}</span>"
            else:
                status = "<span class='chip ok'>ok</span>"
                if rej_total:
                    status += (
                        f" <span class=muted>— {esc(str(rej_total))} rejected:"
                        f" {_rej_parts()}</span>"
                    )
            inp = esc(json.dumps(s.get("input") or {}, sort_keys=True))
            trs.append(
                "<tr>"
                f"<td>{esc(str(s.get('label', '')))}</td>"
                f"<td class=muted>{esc(str(s.get('actor', '')))}<br><span class=muted>{inp}</span></td>"
                f"<td>{esc(str(s.get('raw', 0)))}</td>"
                f"<td>{esc(str(s.get('kept', 0)))}</td>"
                f"<td>{status}</td>"
                "</tr>"
            )
        src_html = (
            "<table><tr><th>Source</th><th>Actor + input</th><th>Raw items</th>"
            "<th>Kept</th><th>Status</th></tr>"
            + "".join(trs)
            + "</table>"
        )
    return (
        "<div class=card><h2>&#129514; Discovery-only test results "
        f"{chip}<span class=muted> · finished {esc(str(state.get('finished_at', '')))}"
        f" · {esc(str(state.get('count', 0)))} candidates"
        + (f" · {esc(str(state.get('limit')))} items/source" if state.get("limit") else "")
        + "</span></h2>"
        "<p class=muted><b>Test path</b> — discovery + scoring only: no supplier sourcing, "
        "no review-store writes, no import/sync. Use it to judge discovery quality; the "
        "normal Run Research button above is unchanged.</p>"
        + (
            f"<div id=discPanelReport hidden>{src_html}</div>"
            if rows_html
            else src_html
        )
        + (
            _tabs_html("pTabs", panel_src_keys + (["report"] if src_html else []), "pSrc")
            + f"<div class=dgrid id=discPanelGrid>{''.join(rows_html)}</div>"
            if rows_html
            else "<p class=muted>No candidates returned.</p>"
        )
        + "</div>"
    )


def run_selector_html(hist: dict | None) -> str:
    """Run-history dropdown (dashboard header): [Date & Time] — [N] items —
    [Status] per saved run; selecting one loads its items instantly from the
    store with zero external calls. Defaults to the most recent run."""
    esc = html.escape
    runs = (hist or {}).get("runs") or []
    opts = ["<option value='' selected>all runs</option>"]
    for r in runs:
        label = (
            f"{esc(str(r.get('finished_at', '')))} — {esc(str(r.get('candidate_count', 0)))}"
            f" items — {esc(str(r.get('status', '')))}"
        )
        opts.append(f"<option value='{esc(str(r.get('id', '')))}'>{label}</option>")
    return (
        "<label class=muted for=gRun>&#128220; Run history</label> "
        "<select id=gRun onchange=gFilter()>" + "".join(opts) + "</select> "
    )


_SRC_TAB_LABELS = {
    "": "All",
    "tiktok": "TikTok",
    "meta-ads": "Meta Ads",
    "pinterest": "Pinterest",
    "trends": "Google Trends",
    "reddit": "Reddit",
    "report": "Report status",
}


def _tabs_html(root_id: str, keys: list, handler: str) -> str:
    """Source tabs — one per source, segregated card browsing."""
    esc = html.escape
    btns = []
    for i, k in enumerate(keys):
        cls = "tab on" if i == 0 else "tab"
        label = _SRC_TAB_LABELS.get(k, k)
        btns.append(
            "<button class='%s' onclick=\"%s(this,'%s')\">%s</button>"
            % (cls, handler, esc(str(k)), esc(label))
        )
    return f"<div class='tabs' id='{root_id}'>" + "".join(btns) + "</div>"


def _disc_card_html(c: dict) -> str:
    """One saved-candidate card: thumbnail, platform/source badges, title,
    score + breakdown, engagement line, View Post + View Store."""
    esc = html.escape
    scores = c.get("score_breakdown") or {}
    m = c.get("engagement") or {}
    plats = " ".join(
        f"<span class=chip>{esc(str(pg))}</span>" for pg in (c.get("platforms") or [])
    )
    post_url = str(c.get("post_url", "") or "")
    product_url = str(c.get("product_url", "") or "")
    post_a = (
        f"<a href='{esc(post_url)}' target=_blank rel=noopener>&#9654; View Post</a>"
        if post_url.startswith("http")
        else ""
    )
    store_a = (
        f"<a href='{esc(product_url)}' target=_blank rel=noopener>&#128722; View Store</a>"
        if product_url.startswith("http")
        else ""
    )
    return (
        f"<div class='card gcard' data-run='{esc(str(c.get('run_id', '')))}' "
        f"data-source='{esc(str(c.get('source_key', '')))}'>"
        + _thumb_html(c.get("thumbnail_url", ""), css="gthumb")
        + f"<div>{plats} <span class=chip>{esc(str(c.get('source_key', '')))}</span></div>"
        f"<h2>{esc(str(c.get('title') or c.get('product_name') or '(untitled)'))}</h2>"
        f"<div class=muted>score <b>{esc(str(c.get('score_total', '')))}</b>"
        f" · growth {esc(str(scores.get('engagement_growth_rate', '')))}"
        f" · cross-platform {esc(str(scores.get('cross_platform_mentions', '')))}"
        f" · trends {esc(str(scores.get('google_trends_momentum', '')))}</div>"
        f"<div class=muted>&#128065; {esc(_fmt_n(m.get('views')))} views"
        f" · &#10084; {esc(_fmt_n(m.get('likes')))} likes"
        f" · &#128172; {esc(_fmt_n(m.get('comments')))} comments"
        f" · &#8599; {esc(_fmt_n(m.get('shares')))} shares"
        f" · &#128722; {esc(_fmt_n(m.get('sold_count')))} sold</div>"
        f"<p>{' · '.join(x for x in (post_a, store_a) if x) or '<span class=muted>no links</span>'}</p>"
        "</div>"
    )


def _saved_run_report_html(r: dict | None, rows: list) -> str:
    """Status report for one saved run, reconstructed from its saved rows.

    Exact per-source fetch counts are captured live only; here 'Raw items'
    counts the rows kept + rejected that were saved for the run.
    """
    esc = html.escape
    feed = str((r or {}).get("feed_mode") or "live")
    actor = {
        "mock": 'MOCK · discovery_mock_data.json {"mock": true}',
        "demo": "DEMO · sample data",
    }.get(feed, "LIVE · Apify actors")
    by: dict = {}
    for c in rows or []:
        k = str(c.get("source_key") or "other")
        d = by.setdefault(k, {"kept": 0, "rej": 0, "reasons": {}})
        if str(c.get("row_status") or "kept") == "kept":
            d["kept"] += 1
        else:
            d["rej"] += 1
            reason = str((c.get("rejection_reasons") or ["?"])[0])
            d["reasons"][reason] = d["reasons"].get(reason, 0) + 1
    order = [k for k in _SRC_TAB_LABELS if k and k != "report"]
    keys = sorted(by, key=lambda k: order.index(k) if k in order else 99)
    trs = []
    for k in keys:
        d = by[k]
        raw = d["kept"] + d["rej"]
        reason_txt = ", ".join(
            "%s ×%d" % (x, n) for x, n in list(d["reasons"].items())[:3]
        )
        if d["kept"]:
            status = "<span class='chip ok'>ok</span>"
            if d["rej"]:
                status += " <span class=muted>— %d rejected: %s</span>" % (d["rej"], reason_txt)
        elif d["rej"]:
            status = "<span class='chip warn'>ok · empty</span>"
            status += " <span class=muted>— all %d rows rejected: %s</span>" % (raw, reason_txt)
        else:
            status = "<span class='chip bad'>failed</span>"
        trs.append(
            "<tr><td>%s</td><td class=muted>%s</td><td>%d</td><td>%d</td><td>%s</td></tr>"
            % (esc(_SRC_TAB_LABELS.get(k, k)), esc(actor), raw, d["kept"], status)
        )
    if not trs:
        return "<p class=muted>No rows saved for this run.</p>"
    return (
        "<table><tr><th>Source</th><th>Actor + input</th><th>Raw items</th>"
        "<th>Kept</th><th>Status</th></tr>" + "".join(trs) + "</table>"
    )


def _disc_grid_html(hist: dict) -> str:
    """B3 dashboard feature: saved discovery candidates grouped by DATE
    (earlier days collapsed, today / the latest run's date open), each date
    listing its runs separately as sub-groups, cards in fixed 3-per-row
    grids (rows grow with the number of results). Source tabs segregate
    cards; the header's Run-history dropdown drills into one run."""
    esc = html.escape
    runs = hist.get("runs") or []
    candidates = hist.get("candidates") or []
    run_meta = {str(r.get("id", "")): r for r in runs}

    by_run: dict = {}
    orphans: list = []
    for c in candidates:
        by_run.setdefault(str(c.get("run_id", "")), []).append(c)
    for rows in by_run.values():
        rows.sort(key=lambda c: -(float(c.get("score_total") or 0)))

    # tabs: all known sources (registry order first, then any extras in data)
    try:
        from .stage1_discover import SOURCES

        tab_keys = [k for k, _l, _p, _i in SOURCES]
    except Exception:
        tab_keys = []
    for c in candidates:
        for k in str(c.get("source_key", "")).split(","):
            k = k.strip()
            if k and k not in tab_keys:
                tab_keys.append(k)

    if "report" not in tab_keys:
        tab_keys.append("report")

    def _run_group(rid: str, r: dict | None, rows: list) -> str:
        meta = r or {}
        finished = str(meta.get("finished_at", "")) or "(unknown run)"
        fm = str(meta.get("feed_mode", "")) or "—"
        status = str(meta.get("status", "")) or "—"
        cards = "".join(_disc_card_html(c) for c in rows)
        head = (
            f"<p class=muted>&#128339; run {esc(finished)} · {esc(fm)} · "
            f"<span class=chip>{esc(status)}</span> · {len(rows)} items</p>"
        )
        if not cards:
            head = head.replace("</p>", " · <b>no saved items</b></p>")
        return (
            f"<div class=rungroup data-run='{esc(rid)}'>{head}"
            f"<div class=dgrid>{cards}</div>"
            f"<div class='report' data-role=report data-run='{esc(rid)}' hidden>"
            + _saved_run_report_html(meta, rows)
            + "</div></div>"
        )

    # date sections: newest first; the newest day (today or the last run's
    # date) is open, earlier days collapsed.
    by_day: dict = {}
    for r in runs:  # store returns newest first
        day = str(r.get("finished_at", ""))[:10] or "(unknown date)"
        by_day.setdefault(day, []).append(r)
    orphan_rows = [c for rid, rows in by_run.items() if rid not in run_meta for c in rows]
    sections = []
    open_day = next(iter(by_day), "")
    for day, day_runs in by_day.items():
        groups = []
        day_items = 0
        for r in day_runs:
            rid = str(r.get("id", ""))
            rows = by_run.get(rid, [])
            day_items += len(rows)
            groups.append(_run_group(rid, r, rows))
        open_attr = " open" if day == open_day else ""
        sections.append(
            f"<details class=day{open_attr}><summary>&#128197; {esc(day)} — "
            f"{len(day_runs)} run{'s' if len(day_runs) != 1 else ''} · {day_items} items</summary>"
            + "".join(groups)
            + "</details>"
        )
    if orphan_rows:
        sections.append(
            "<details class=day><summary>&#128197; other runs</summary>"
            + _run_group("(unknown)", None, orphan_rows)
            + "</details>"
        )

    body = "".join(sections) or (
        "<p class=muted>No saved runs yet — tap <b>Load Mock Data</b> (instant, $0) or "
        "run a discovery test / Run Research. Every run is saved here for browsing.</p>"
    )
    return (
        "<div class=card><h2>&#128202; Discovery results "
        "<span class=muted>(saved runs, newest day open)</span></h2>"
        "<p class=muted>Thumbnails load lazily from source CDNs; broken or expired "
        "links fall back to a placeholder. Cards are grouped by date (earlier days "
        "collapsed) and listed per run.</p>"
        + _tabs_html("gTabs", tab_keys, "gSrc")
        + f"<div id=discGrid>{body}</div></div>"
    )


_NAV_VIEWS = (
    ("research", "Research"),
    ("activity", "Activity"),
    ("integrations", "Integrations &amp; config"),
    ("approvals", "Approvals"),
)


def _nav_html(view: str) -> str:
    links = []
    for key, label in _NAV_VIEWS:
        cls = "nav on" if key == view else "nav"
        links.append(f"<a class='{cls}' href='?view={key}'>{label}</a>")
    return "<p class=navrow>" + " ".join(links) + "</p>"


def dashboard_html(
    rows: list,
    notice: str | None = None,
    meta: dict | None = None,
    disc: dict | None = None,
    disc_hist: dict | None = None,
    view: str = "research",
) -> str:
    """One console, several logical pages.

    Research = header controls + stats + results (the main page); Activity =
    pipeline log; Integrations & config = sources + environment tables;
    Approvals = review queue. Nothing is removed — sections just live in
    their own view.
    """
    rows = rows or []
    meta = meta or {}
    if view not in {k for k, _l in _NAV_VIEWS}:
        view = "research"
    mode_chip = (
        "<span class='chip ok'>LIVE MODE</span>"
        if os.environ.get("APIFY_TOKEN")
        else "<span class='chip warn'>DEMO MODE — APIFY_TOKEN not set</span>"
    )
    note = f"<p class=muted>{html.escape(notice)}</p>" if notice else ""
    actions = (
        f"<p>{mode_chip} "
        "<button onclick='post(&#39;/api/run&#39;,this)'>&#9654; Run Research</button>"
        "<button class=warn onclick='post(&#39;/api/sync&#39;,this)'>&#10004; Sync approvals</button>"
        "<label class=muted for=discLimit>&#129514; items/source</label> "
        "<select id=discLimit title='Max results per source'>"
        "<option>1</option><option selected>2</option><option>5</option>"
        "<option>10</option><option>20</option></select> "
        "<button class=disc onclick='discTest(this)'>&#129514; Discovery-only test</button>"
        "<button class=disc onclick='discTest(this,1)'>&#127916; Load Mock Data</button>"
        + run_selector_html(disc_hist)
        + "<button class=sec onclick='post(&#39;/api/logout&#39;)'>Log out</button></p>"
    )
    compact = (
        f"<p>{mode_chip} "
        "<button class=sec onclick='post(&#39;/api/logout&#39;)'>Log out</button></p>"
    )
    def _sec(key: str, content: str) -> str:
        hide = "" if key == view else " hidden"
        return f"<div class=pgview id=pg-{key}{hide}>" + content + "</div>"

    research = (
        actions
        + note
        + f"<div class=stats>{_stats_cards(rows, meta)}</div>"
        + "<div id=discpanel>"
        + _disc_test_html(disc or {})
        + "</div>"
        + _disc_grid_html(disc_hist or {})
    )
    activity = _activity_html(rows, meta)
    integrations = (
        "<div class=card><h2>&#128752; Sources scanned</h2>"
        "<table><tr><th>Source</th><th>Tool</th><th>Status</th><th>In results</th></tr>"
        + _sources_rows_html(rows)
        + "</table></div>"
        + "<div class=card><h2>&#9881;&#65039; Environment &amp; configuration</h2>"
        "<p class=muted>Secret values are never displayed here — only whether they are set.</p>"
        "<table><tr><th>Group</th><th>Variable</th><th>Status</th></tr>"
        + _env_rows_html()
        + "</table></div>"
    )
    approvals = "<h2>&#128203; Review queue</h2>" + _review_cards(rows)
    body = (
        "<h1>TrendScout <span class=muted>research console</span></h1>"
        + _nav_html(view)
        + "<button class=sec onclick='post(&#39;/api/logout&#39;)'>Log out</button>"
        + _sec("research", research)
        + _sec("activity", activity)
        + _sec("integrations", integrations)
        + _sec("approvals", approvals)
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


def _default_disc_test_runner(item_limit: int | None = None, force_mock: bool = False) -> list:
    from .config import get_config
    from .pipeline import run_discovery_test

    return run_discovery_test(get_config(), item_limit=item_limit, force_mock=force_mock)


def _default_syncer() -> list:
    from .config import get_config
    from .stage4_review import sync_approvals

    return sync_approvals(get_config())


def _derive_meta(rows: list) -> dict:
    from urllib.parse import urlparse

    plats: dict = {}
    doms: dict = {}
    for r in rows:
        for p in str(r.get("platforms", "")).replace("|", " ").replace(",", " ").split():
            plats[p.lower()] = plats.get(p.lower(), 0) + 1
        for n in (1, 2, 3):
            netloc = urlparse(str(r.get(f"supplier_{n}_link", "") or "")).netloc.lower()
            if netloc:
                netloc = netloc.replace("www.", "")
                doms[netloc] = doms.get(netloc, 0) + 1
    return {"count": len(rows), "platforms": plats, "supplier_domains": doms}


def _recover_rows(data_dir: str) -> list:
    """Rebuild the on-page view from the review table after an instance wipe.

    Instance-local /tmp state dies on redeploy, cold start, or when a request
    lands on a different instance. The Google Sheet (when configured) or the
    local CSV holds the same rows — decisions included — so the dashboard can
    come back from there instead of showing an empty page.
    """
    from .config import get_config
    from .sheets import CsvReviewWriter, build_writer

    cfg = get_config()
    try:
        if cfg.supabase_url and cfg.supabase_service_role_key:
            from .supabase_store import SupabaseReviewWriter

            return SupabaseReviewWriter(cfg.supabase_url, cfg.supabase_service_role_key).read_rows()
        if cfg.google_sheet_id and (cfg.google_service_account_json or cfg.google_service_account_file):
            return build_writer(cfg).read_rows()
        return CsvReviewWriter(os.path.join(data_dir, "review_queue.csv")).read_rows()
    except Exception:
        return []


def _default_state_reader(data_dir: str | None = None) -> list:
    from .config import get_config

    data_dir = data_dir or get_config().data_dir
    rows = _load_state_dir(data_dir)
    return rows or _recover_rows(data_dir)


def _save_state(cfg, rows: list) -> None:
    os.makedirs(cfg.data_dir, exist_ok=True)
    with open(os.path.join(cfg.data_dir, "web_state.json"), "w") as f:
        json.dump(rows, f)


def _load_state(cfg) -> list:
    return _load_state_dir(cfg.data_dir)


def _load_state_dir(data_dir: str) -> list:
    try:
        with open(os.path.join(data_dir, "web_state.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _save_state_dir(data_dir: str, rows: list) -> None:
    os.makedirs(data_dir, exist_ok=True)
    with open(os.path.join(data_dir, "web_state.json"), "w") as f:
        json.dump(rows, f)


def _default_sheet_decider(key: str, decision: str) -> str:
    from .config import get_config
    from .sheets import apply_decision, build_writer

    return apply_decision(build_writer(get_config()), key, decision)


def _save_meta(data_dir: str, rows: list) -> None:
    meta = _derive_meta(rows)
    meta["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    os.makedirs(data_dir, exist_ok=True)
    with open(os.path.join(data_dir, "run_meta.json"), "w") as f:
        json.dump(meta, f)


def _load_meta(data_dir: str) -> dict:
    try:
        with open(os.path.join(data_dir, "run_meta.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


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
    sheet_decider=None,
    disc_runner=None,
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
            if state_reader is not None:
                rows = state_reader()
            else:
                rows = _default_state_reader(data_dir)
            meta: dict = {}
            try:
                if data_dir is None:
                    from .config import get_config

                    data_dir = get_config().data_dir
                meta = _load_meta(data_dir)
            except Exception:
                meta = {}
            if not meta and rows:
                meta = _derive_meta(rows)  # recovered after an instance wipe
            disc: dict = {}
            try:
                if data_dir is not None:
                    disc = _load_disc_test(data_dir)
            except Exception:
                disc = {}
            disc_hist: dict = {"runs": [], "candidates": []}
            try:
                from .discovery_store import get_store

                _store = get_store()
                disc_hist = {
                    "runs": _store.load_runs(25),
                    "candidates": _store.load_candidates(limit=200),
                }
            except Exception:
                disc_hist = {"runs": [], "candidates": []}
            _vv = headers.get("view") or ""
            if not _vv:
                _vv = (parse_qs(os.environ.get("QUERY_STRING") or "").get("view") or [""])[0]
            view_v = (_vv[0] if isinstance(_vv, list) else str(_vv)) or "research"
            return 200, _html_headers(), dashboard_html(
                rows, meta=meta, disc=disc, disc_hist=disc_hist, view=view_v
            )
        return 200, _html_headers(), login_html()

    # ── every action endpoint requires a valid session (server-side gate) ──
    if not check_auth(headers, secret):
        return 401, _json_headers(), json.dumps({"error": "unauthorized"})

    if route == "decide" and method == "POST":
        form = parse_qs((body or b"").decode("utf-8", "replace"))
        key = (form.get("key") or [""])[0].strip()
        decision = (form.get("decision") or [""])[0].strip().lower()
        if decision not in ("approved", "rejected", "pending"):
            return 400, _json_headers(), json.dumps({"ok": False, "error": "invalid decision"})
        if not key:
            return 400, _json_headers(), json.dumps({"ok": False, "error": "missing key"})
        if data_dir is None:
            from .config import get_config

            data_dir = get_config().data_dir
        pretty = {"approved": "Approved", "rejected": "Rejected", "pending": "Pending"}[decision]
        rows = _load_state_dir(data_dir)

        def _flip(rs: list) -> bool:
            got = False
            for r in rs:
                if str(r.get("canonical_key", "")) == key:
                    r["Approve/Reject"] = pretty
                    got = True
            return got

        hit = _flip(rows)
        if not hit:
            rows = _recover_rows(data_dir)  # fresh instance: pull from sheet/CSV
            hit = _flip(rows)
        if not hit:
            return 404, _json_headers(), json.dumps({"ok": False, "error": "unknown row"})
        _save_state_dir(data_dir, rows)  # page reflects it immediately
        sheet_result = "skipped"
        try:
            sheet_result = (sheet_decider or _default_sheet_decider)(key, pretty)
        except Exception as err:  # the sheet is a mirror; never lose the decision
            sheet_result = f"error: {redact_secrets(str(err))}"
        return (
            200,
            _json_headers(),
            json.dumps({"ok": True, "key": key, "decision": pretty, "sheet": sheet_result}),
        )

    if route == "run" and method == "POST":
        try:
            rows = (runner or _default_runner)()
            try:
                if data_dir is None:
                    from .config import get_config

                    data_dir = get_config().data_dir
                _save_meta(data_dir, rows)
            except Exception:
                pass  # meta is display-only; never fail the run over it
            body = json.dumps({"ok": True, "count": len(rows), "rows": rows})
            return 200, _json_headers(), redact_secrets(body)
        except Exception as err:  # surfaced to the authenticated user only
            return _safe_500(err)

    if route == "disc_test" and method == "POST":
        # Discovery-only TEST path: stage 1 + stage 2 only. Never touches
        # supplier sourcing, review-store writes, or import/sync.
        try:
            limit = 2
            force_mock = False
            try:
                qs = parse_qs((body or b"").decode("utf-8", "replace"))
                limit = int((qs.get("limit") or ["2"])[0])
            except (ValueError, TypeError):
                limit = 2
            try:
                force_mock = (qs.get("mock") or [""])[0] in ("1", "true", "yes", "on")
            except (NameError, AttributeError):
                force_mock = False
            limit = max(1, min(limit, 20))  # clamp: 1..20 items per source
            candidates = (disc_runner or _default_disc_test_runner)(
                item_limit=limit, force_mock=force_mock
            )
            if data_dir is None:
                from .config import get_config

                data_dir = get_config().data_dir
            from .stage1_discover import _mock_enabled

            if _mock_enabled(force_mock):
                mode = "MOCK"
            else:
                mode = "LIVE" if os.environ.get("APIFY_TOKEN") else "DEMO"
            from .stage1_discover import LAST_SOURCE_STATUS

            sources = list(LAST_SOURCE_STATUS)
            payload = {
                "finished_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "mode": mode,
                "limit": limit,
                "count": len(candidates),
                "sources": sources,
                "candidates": candidates,
            }
            try:
                _save_disc_test(data_dir, payload)
            except Exception:
                pass  # panel state is display-only; never fail the test over it
            body = json.dumps(
                {
                    "ok": True,
                    "count": len(candidates),
                    "mode": mode,
                    "limit": limit,
                    "sources": sources,
                    "panel_html": _disc_test_html(payload),
                    "candidates": candidates,
                }
            )
            return 200, _json_headers(), redact_secrets(body)
        except Exception as err:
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
        req = dict(self.headers)
        try:
            from urllib.parse import parse_qs as _pqs, urlparse as _up
            for k, v in (_pqs(_up(self.path).query or "").items()):
                req[k] = v
        except Exception:
            pass
        status, headers, text = handle(method, self.route, req, body)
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
