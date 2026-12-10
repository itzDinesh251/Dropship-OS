"""Stage 2 — Dedupe & scoring. Fuzzy product names + perceptual thumbnail
hashes cluster the raw feed; the spec formula scores each cluster; only rows
above the threshold survive, capped at top-N. Every row keeps its clickable
content links as proof of demand."""

from __future__ import annotations

from .config import Config, get_config
from .dedupe import cluster_items, representative, slug
from .scoring import score_products


def merge_raw_items(items: list) -> list:
    """Cluster near-identical products across platforms into merged products."""
    groups = cluster_items(items, lambda it: it.get("image_hash"))
    merged = []
    for group in groups:
        rep = representative(group)
        keyword = min(
            (i.get("keyword", "").strip() for i in group if i.get("keyword", "").strip()),
            key=len,
            default="",
        )
        platforms = sorted(
            {p for i in group for p in (i.get("platforms") or [i["source_platform"]])}
        )
        source_keys = sorted({str(i.get("source_key") or "") for i in group if i.get("source_key")})
        product_url = next((i.get("product_url") for i in group if i.get("product_url")), "")
        links: list = []
        seen_urls: set = set()
        for i in group:
            u = i["content_url"]
            if u not in seen_urls:
                seen_urls.add(u)
                links.append({"platform": i["source_platform"], "url": u})
        metrics = {
            k: sum((i["engagement_metrics"].get(k) or 0) for i in group)
            for k in ("views", "likes", "comments", "shares", "sold_count")
        }
        merged.append(
            {
                "canonical_key": slug(rep["product_name"]),
                "canonical_name": rep["product_name"],
                "thumbnail_image_url": rep["thumbnail_image_url"],
                "thumbnail_candidates": [u for u in (rep.get("thumbnail_candidates") or []) if u]
                or ([rep["thumbnail_image_url"]] if rep.get("thumbnail_image_url") else []),
                "product_url": product_url or "",
                "source_keys": source_keys,
                "items": group,
                "platforms": platforms,
                "content_links": links,
                "engagement_metrics": metrics,
                "keyword": keyword,
                "first_seen": min(i["date_scraped"] for i in group),
                "first_seen_ts": min(i.get("date_first_seen") or i["date_scraped"] for i in group),
            }
        )
    return merged


def stage2_score_and_dedupe(raw_data: list, cfg: Config | None = None, signals: list | None = None) -> list:
    """Raw rows -> scored candidates (spec formula, threshold + top-N cap)."""
    cfg = cfg or get_config()
    if signals is None:
        from .stage1_discover import LAST_SIGNALS

        signals = LAST_SIGNALS or []
    products = merge_raw_items(raw_data)
    return score_products(
        products,
        signals,
        threshold=cfg.score_threshold,
        top_n=cfg.top_n_per_week,
    )
