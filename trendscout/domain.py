"""Stage 3 — supplier domain policy (ported 1:1 from the audited engine).

Wholesale/dropship marketplaces ONLY. Retailers and influencer/creator
storefronts are denied. Matching is boundary-safe: subdomains pass
("m.aliexpress.com"), suffix spoofs do not ("evilaliexpress.com",
"aliexpress.com.evil.com"). Deny wins over allow; unparseable URLs fail
closed (rejected).
"""

from __future__ import annotations

from urllib.parse import urlparse

ALLOWED_DOMAINS = [
    "aliexpress.com",
    "cjdropshipping.com",
    "spocket.co",
    "zendrop.com",
    "1688.com",
    "alibaba.com",
]

DENIED_DOMAINS = [
    # retailers
    "amazon.com",
    "walmart.com",
    "target.com",
    "ebay.com",
    "etsy.com",
    "bestbuy.com",
    "wayfair.com",
    "costco.com",
    # influencer / creator storefronts
    "myshopify.com",
    "shopify.com",
    "stan.store",
    "beacons.ai",
    "gumroad.com",
    "linktr.ee",
    "poshmark.com",
    "depop.com",
]


def _host(url: str) -> str:
    try:
        h = urlparse(url).hostname or ""
        h = h.lower()
        return h[4:] if h.startswith("www.") else h
    except Exception:
        return ""


def _hit(host: str, domain: str) -> bool:
    # Boundary-safe suffix match: "m.aliexpress.com" passes,
    # "evilaliexpress.com" and "aliexpress.com.evil.com" do not.
    return host == domain or host.endswith("." + domain)


def domain_allowed(url: str) -> bool:
    host = _host(url)
    if not host:
        return False  # fail closed
    if any(_hit(host, d) for d in DENIED_DOMAINS):
        return False  # deny wins
    return any(_hit(host, d) for d in ALLOWED_DOMAINS)
