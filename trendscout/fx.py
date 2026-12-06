"""USD FX normalization for cross-currency supplier ranking (ported policy).

Free, keyless sources:
    1. https://open.er-api.com/v6/latest/USD   (160+ currencies, daily)
    2. https://api.frankfurter.app/latest?from=USD  (ECB reference rates)

Policy — honest, never guesses:
  * USD passes through unchanged even with no rates available.
  * A non-USD price with no usable rate converts to None -> ranks LAST,
    exactly like an unpriced listing. Raw numbers are never compared
    across currencies and no rate is ever invented.
  * Rates cached 24h in-process; failed refresh reuses the last good
    snapshot; repeated failures are negative-cached 15 min.
"""

from __future__ import annotations

import time

import requests

SOURCES = [
    "https://open.er-api.com/v6/latest/USD",
    "https://api.frankfurter.app/latest?from=USD",
]

SUCCESS_TTL_S = 24 * 60 * 60
FAILURE_TTL_S = 15 * 60

_cache: dict | None = None  # {"at": ts, "rates": dict|None, "ok": bool}


def usd_price(price, currency, rates) -> float | None:
    """Pure conversion. None = unknown (non-USD with no rate, or price <= 0)."""
    try:
        p = float(price)
    except (TypeError, ValueError):
        return None
    if p <= 0:
        return None
    cur = (currency or "USD").upper()
    if cur == "USD":
        return p  # USD is the base — no rate needed
    if not rates:
        return None
    r = rates.get(cur)
    try:
        r = float(r)
    except (TypeError, ValueError):
        return None
    if r <= 0:
        return None
    return p / r


def get_usd_rates(session=None) -> dict | None:
    """Fetch USD-based rates (cached). None when unreachable and never cached."""
    global _cache
    now = time.time()
    if _cache is not None:
        ttl = SUCCESS_TTL_S if _cache["ok"] else FAILURE_TTL_S
        if now - _cache["at"] < ttl:
            return _cache["rates"]

    sess = session or requests.Session()
    rates = None
    for url in SOURCES:
        try:
            res = sess.get(url, timeout=8)
            if not res.ok:
                continue
            data = res.json()
            candidate = data.get("rates") if isinstance(data, dict) else None
            if isinstance(candidate, dict) and candidate:
                rates = candidate
                break
        except Exception:
            continue

    if rates:
        _cache = {"at": now, "rates": rates, "ok": True}
        return rates
    # Failure: negative-cache (a blocked network must not retry every call),
    # but keep serving a stale snapshot if we ever had one.
    stale = _cache["rates"] if _cache else None
    _cache = {"at": now, "rates": stale, "ok": False}
    return stale


def set_rates_for_tests(rates: dict | None) -> None:
    global _cache
    _cache = {"at": time.time(), "rates": rates, "ok": rates is not None}


def reset_rates() -> None:
    global _cache
    _cache = None
