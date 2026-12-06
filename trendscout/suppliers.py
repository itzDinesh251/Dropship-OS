"""Stage 3 — supplier normalization, FX-aware ranking, marketplace adapters.

Ranking (spec): rating * sold_count / price, computed on the USD-normalized
price so mixed-currency quotes compare fairly. Unpriced or unconvertible
prices rank LAST (0). Missing ratings/sold default to 0 — never fabricated
to push a hit up the list.
"""

from __future__ import annotations

from urllib.parse import urlparse

import requests

from .apify import as_num, as_str, run_actor
from .config import Config
from .domain import domain_allowed
from .fx import get_usd_rates, usd_price
from .redaction import redact_secrets


def normalize_result(r: dict) -> dict | None:
    url = as_str(r.get("url") or r.get("productUrl") or r.get("link"))
    if not url:
        return None
    try:
        domain = (urlparse(url).hostname or "").removeprefix("www.")
    except Exception:
        return None
    if not domain:
        return None
    return {
        "supplier_name": as_str(
            r.get("sellerName") or r.get("supplierName") or r.get("shopName") or r.get("title"),
            domain,
        ),
        "supplier_domain": domain,
        "supplier_url": url,
        "price": as_num(r.get("price") if r.get("price") is not None else r.get("minPrice") if r.get("minPrice") is not None else r.get("salePrice")),
        "currency": as_str(r.get("currency"), "USD").upper(),
        "moq": as_num(r.get("moq") if r.get("moq") is not None else r.get("minOrderQuantity"), 1),
        "shipping_time": as_str(
            r.get("shippingTime") or r.get("deliveryTime") or r.get("shipping"), "7-15 days"
        ),
        # Rank-affecting fields default to 0 (rank last) — never fabricate.
        "rating": as_num(r.get("rating") if r.get("rating") is not None else r.get("starRating")),
        "sold_count": as_num(
            r.get("soldCount") if r.get("soldCount") is not None else r.get("sold") if r.get("sold") is not None else r.get("orders")
        ),
        "rank_score": 0.0,
        "price_usd": None,
        "image_url": as_str(r.get("imageUrl") or r.get("image")) or None,
    }


def rank_score(s: dict) -> float:
    """rating * sold / price_usd. No USD price -> 0 (rank last)."""
    p = s.get("price_usd")
    if not isinstance(p, (int, float)) or p <= 0:
        return 0.0
    return (s.get("rating") or 0) * (s.get("sold_count") or 0) / p


def filter_and_rank(matches: list, rates: dict | None = None, top_k: int = 3) -> list:
    allowed = [m for m in matches if domain_allowed(m["supplier_url"])]
    # Dedupe by URL (ignoring fragments)
    seen: set = set()
    unique = []
    for m in allowed:
        k = m["supplier_url"].split("#")[0]
        if k in seen:
            continue
        seen.add(k)
        unique.append(m)
    # Normalize every price to USD once, centrally (adapter + demo rows alike).
    for m in unique:
        m["price_usd"] = usd_price(m["price"], m.get("currency"), rates)
        m["rank_score"] = rank_score(m)
    unique.sort(key=lambda m: -m["rank_score"])
    top = unique[:top_k]
    # Normalize rank_score to 0..1 for display
    max_score = max([1.0] + [m["rank_score"] for m in top])
    for m in top:
        m["rank_score"] = round(m["rank_score"] / max_score, 4)
    return top


# ── Live marketplace adapters (direct REST, no middleware) ──────────────────


def _search_cj(keyword: str, cfg: Config, session=None) -> list:
    if not cfg.cj_api_key:
        return []
    sess = session or requests.Session()
    res = sess.post(
        "https://developers.cjdropshipping.com/api2.0/v1/product/list",
        headers={"CJ-Access-Token": cfg.cj_api_key, "Content-Type": "application/json"},
        json={"pageNum": 1, "pageSize": 10, "productNameEn": keyword},
        timeout=20,
    )
    if not res.ok:
        return []
    rows = (res.json().get("data") or {}).get("list") or []
    out = []
    for r in rows:
        out.append(
            normalize_result(
                {
                    **r,
                    "url": f"https://cjdropshipping.com/product/p-{as_str(r.get('pid'))}.html",
                    "supplierName": "CJdropshipping",
                }
            )
        )
    return [m for m in out if m]


def _search_keyed(base: str, key: str, keyword: str, session=None) -> list:
    sess = session or requests.Session()
    res = sess.get(
        f"{base}?search={requests.utils.quote(keyword)}&limit=10",
        headers={"Authorization": f"Bearer {key}"},
        timeout=20,
    )
    if not res.ok:
        return []
    rows = res.json().get("data") or []
    return [m for m in (normalize_result(r) for r in rows) if m]


def find_suppliers(
    canonical_key_or_name: str,
    keyword: str,
    thumbnail_url: str,
    cfg: Config,
    mode: str,
    session=None,
) -> list:
    """Top-3 ranked wholesale/dropship suppliers for one candidate.

    Demo mode falls back to the curated catalog (which deliberately includes
    retail/creator hits so domain filtering is visible). LIVE mode must never
    fabricate suppliers — an empty result stays empty and retries next run.
    """
    matches: list = []

    if cfg.apify_token:
        try:
            rows = run_actor(
                cfg.apify_token,
                cfg.aliexpress_reverse_actor,
                {"imageUrl": thumbnail_url, "keyword": keyword},
            )
            matches.extend(m for m in (normalize_result(r) for r in rows) if m)
        except Exception as err:  # keep the pipeline alive with other sources
            print(f"[sourcing] AliExpress reverse image search: {redact_secrets(str(err))}")
        try:
            matches.extend(_search_cj(keyword, cfg, session))
        except Exception as err:
            print(f"[sourcing] CJdropshipping: {redact_secrets(str(err))}")
        for key, base in (
            (cfg.spocket_api_key, "https://api.spocket.co/v1/products"),
            (cfg.zendrop_api_key, "https://api.zendrop.com/v1/products"),
        ):
            if not key:
                continue
            try:
                matches.extend(_search_keyed(base, key, keyword, session))
            except Exception as err:
                print(f"[sourcing] {base}: {redact_secrets(str(err))}")

    if not matches and mode == "demo":
        from .demo_data import demo_suppliers_for

        matches = demo_suppliers_for(canonical_key_or_name)

    # Cross-currency fairness: fetch free USD FX rates only when a non-USD
    # quote is present. On failure non-USD rows rank last — raw numbers are
    # never compared across currencies.
    needs_fx = any((m.get("currency") or "USD").upper() != "USD" for m in matches)
    rates = get_usd_rates(session) if needs_fx else None
    return filter_and_rank(matches, rates, top_k=cfg.top_n_suppliers)
