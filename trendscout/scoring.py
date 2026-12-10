"""Stage 2 — scoring (spec formula, ported from the audited engine).

    score = engagement_growth_rate * 0.4
          + cross_platform_mentions * 0.3
          + google_trends_momentum * 0.3

Keep only items above SCORE_THRESHOLD, capped at TOP_N_PER_WEEK.
"""

from __future__ import annotations

import math
import re
import time


def engagement_score(m: dict) -> float:
    """Raw engagement magnitude (weighted event score)."""
    return (
        (m.get("views") or 0)
        + (m.get("likes") or 0) * 2
        + (m.get("comments") or 0) * 4
        + (m.get("shares") or 0) * 3
        + (m.get("sold_count") or 0) * 25
    )


def clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def contains_phrase(haystack: str, phrase: str) -> bool:
    """"fan" must not match "fantastic", but must match "portable neck fan cooler"."""
    if not phrase:
        return False
    esc = re.escape(phrase)
    return re.search(rf"(?:^|[^a-z0-9]){esc}(?:$|[^a-z0-9])", haystack) is not None


def trend_momentum_for(product: dict, signals: list) -> float:
    kw = (product.get("keyword") or "").lower().strip()
    name = product["canonical_name"].lower()
    best = 0.0
    for s in signals:
        k = (s.get("keyword") or "").lower().strip()
        if len(k) < 3:
            continue  # tiny keywords would match everything
        match = (
            k == kw
            or (len(kw) >= 3 and (contains_phrase(kw, k) or contains_phrase(k, kw)))
            or contains_phrase(name, k)
        )
        # Multiple signals can match — take the strongest evidence.
        if match:
            best = max(best, clamp01((s.get("momentum") or 0) / 100))
    return best


def score_products(
    products: list, signals: list, *, threshold: float, top_n: int, now: float | None = None
) -> list:
    now = now if now is not None else time.time()

    # Cohort-normalized growth (log scale). `current` is the SUM of engagement
    # across merged rows, so the baseline is the SUM of per-row baselines too —
    # otherwise multi-item clusters get inflated growth.
    raw_growth = []
    for p in products:
        current = engagement_score(p["engagement_metrics"])
        baseline = sum(i.get("baseline_engagement_score") or 0 for i in p["items"])
        first_seen = p.get("first_seen_ts") or now
        days = max(1.0, (now - first_seen) / 86400.0)
        delta = current - baseline
        if delta <= 0 and (now - first_seen) < 86400.0:
            # Brand-new arrival (its baseline was seeded in this very run, so
            # there is no time-series to measure yet): rank it on engagement
            # VOLUME instead — an exploding product that just appeared must
            # never score 0 growth merely for being new. From its second day
            # on, real delta-against-baseline growth takes over.
            raw_growth.append(current / days)
        else:
            raw_growth.append(max(0.0, delta) / days)

    # Normalize against the 90th-percentile growth, not the raw max: one
    # runaway outlier must not crush every other product's growth term.
    sorted_growth = sorted(raw_growth)
    idx = round(0.9 * (len(sorted_growth) - 1)) if sorted_growth else 0
    ref = max(1.0, sorted_growth[idx] if sorted_growth else 1.0)

    def norm(g: float) -> float:
        return clamp01(math.log10(1 + g) / math.log10(1 + ref))

    scored = []
    for p, g in zip(products, raw_growth):
        engagement_growth_rate = norm(g)
        cross_platform_mentions = clamp01(len(p["platforms"]) / 3)
        google_trends_momentum = trend_momentum_for(p, signals)
        total = round(
            engagement_growth_rate * 0.4
            + cross_platform_mentions * 0.3
            + google_trends_momentum * 0.3,
            4,
        )
        scored.append(
            {
                "id": f"cand_{p['canonical_key']}",
                "product_name": p["canonical_name"],
                "canonical_key": p["canonical_key"],
                "platforms": p["platforms"],
                "source_keys": p.get("source_keys") or [],
                "content_links": p["content_links"],
                "thumbnail_image_url": p["thumbnail_image_url"],
                "thumbnail_candidates": p.get("thumbnail_candidates") or [],
                "product_url": p.get("product_url") or "",
                "engagement_metrics": p["engagement_metrics"],
                "keyword": p.get("keyword") or "",
                "scores": {
                    "engagement_growth_rate": round(engagement_growth_rate, 4),
                    "cross_platform_mentions": round(cross_platform_mentions, 4),
                    "google_trends_momentum": round(google_trends_momentum, 4),
                    "total": total,
                },
                "suppliers": [],
                "status": "pending",
                "merged_item_ids": [i["id"] for i in p["items"]],
                "first_seen": p.get("first_seen") or "",
                "date_scored": "",
            }
        )

    scored = [c for c in scored if c["scores"]["total"] >= threshold]
    scored.sort(key=lambda c: -c["scores"]["total"])
    return scored[:top_n]
