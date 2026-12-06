"""Import-on-approve: create the DRAFT product from an approved review row.

Provider auto-selection (direct REST, no middleware):
    Shopify Admin API  >  AutoDS webhook  >  DSers webhook  >  demo record.
Retail markup is computed on the USD-normalized cost — a ¥720 quote must not
become "$1,800 retail".
"""

from __future__ import annotations

import re

import requests

from .config import Config
from .redaction import redact_secrets


def build_draft_product(row: dict) -> dict:
    """Build the import payload from a flat review-sheet row."""
    supplier_name = row.get("supplier_1_name") or ""
    supplier_link = row.get("supplier_1_link") or ""
    price = _num(row.get("supplier_1_price"))
    currency = (row.get("supplier_1_currency") or "USD").upper()
    price_usd = row.get("supplier_1_price_usd")
    price_usd = _num(price_usd) if price_usd not in (None, "") else None

    cost_usd = price_usd if (price_usd and price_usd > 0) else (price if currency == "USD" and price > 0 else None)
    base = cost_usd if cost_usd else 10.0
    # Simple keystone markup (cost × 2.5, charm pricing), floor 9.99.
    suggested_retail = max(9.99, round(base * 2.5 * 100) / 100 - 0.01)

    platforms = row.get("platforms") or ""
    proof = row.get("proof_links") or row.get("content_url") or ""
    description = (
        f"{row.get('product_name', '')} — trending across {platforms} "
        f"(TrendScout score {row.get('score', '')}). "
        + (f"Proof of demand: {proof}. " if proof else "")
        + (
            f"Fulfilled by {supplier_name}, ships in {row.get('supplier_1_shipping', '')}, "
            f"MOQ {row.get('supplier_1_moq', 1)}. "
            if supplier_name
            else ""
        )
        + "Discovered & validated by TrendScout."
    )
    tags = ["trendscout"] + [p.strip().lower().replace(" ", "-") for p in platforms.split(",") if p.strip()]
    if row.get("keyword"):
        tags.append(row["keyword"])

    return {
        "title": row.get("product_name", ""),
        "description": description,
        "images": [row.get("thumbnail_image_url")] if row.get("thumbnail_image_url") else [],
        "supplier_url": supplier_link,
        "supplier_name": supplier_name,
        "cost": price if price > 0 else 10.0,  # raw supplier quote (see currency)
        "cost_usd": cost_usd,  # USD-normalized cost (None = unconvertible)
        "price": suggested_retail,
        "currency": currency,
        "moq": _num(row.get("supplier_1_moq"), 1),
        "shipping_time": row.get("supplier_1_shipping", ""),
        "tags": tags,
        "status": "draft",
        "proof_of_demand": proof,
        "trendscout_score": row.get("score", ""),
    }


def _num(v, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _post_json(url: str, body: dict, headers: dict | None = None, session=None) -> dict:
    sess = session or requests.Session()
    try:
        res = sess.post(
            url,
            json=body,
            headers={"Content-Type": "application/json", **(headers or {})},
            timeout=25,
        )
        text = res.text[:200]
        external_id = ""
        try:
            parsed = res.json()
            p = parsed.get("product", parsed) if isinstance(parsed, dict) else {}
            external_id = str(p.get("id") or p.get("product_id") or p.get("orderId") or "")
        except Exception:
            pass
        return {"ok": res.ok, "id": external_id, "detail": redact_secrets(f"{res.status_code} {text}")}
    except Exception as err:
        return {"ok": False, "id": "", "detail": redact_secrets(str(err))}


def import_candidate(row: dict, cfg: Config, session=None) -> dict:
    """Import an approved row as a draft product. Returns {provider, external_id, detail}."""
    payload = build_draft_product(row)

    if cfg.shopify_store_domain and cfg.shopify_admin_token:
        domain = cfg.shopify_store_domain.removeprefix("https://").rstrip("/")
        res = _post_json(
            f"https://{domain}/admin/api/2024-10/products.json",
            {"product": {**payload, "status": "draft"}},
            {"X-Shopify-Access-Token": cfg.shopify_admin_token},
            session,
        )
        if res["ok"]:
            return {"provider": "Shopify", "external_id": res["id"], "detail": res["detail"], "payload": payload}
        return {"provider": "Shopify", "external_id": "", "detail": f"FAILED {res['detail']}", "payload": payload}

    if cfg.autods_webhook_url:
        res = _post_json(cfg.autods_webhook_url, payload, session=session)
        return {"provider": "AutoDS", "external_id": res["id"], "detail": res["detail"], "payload": payload}

    if cfg.dsers_webhook_url:
        res = _post_json(cfg.dsers_webhook_url, payload, session=session)
        return {"provider": "DSers", "external_id": res["id"], "detail": res["detail"], "payload": payload}

    # No provider configured: simulated import (demo mode).
    slug = re.sub(r"[^a-z0-9]+", "-", (row.get("product_name") or "item").lower()).strip("-")[:12]
    return {
        "provider": "Demo (draft simulated)",
        "external_id": f"draft_{slug or 'item'}",
        "detail": "no Shopify/AutoDS/DSers credentials configured",
        "payload": payload,
    }
