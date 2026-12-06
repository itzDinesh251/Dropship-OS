"""Rule locks ported from the audited engine's self-test.

These rules were hardened over three review rounds — domain suffix attacks,
FX honesty, ranking defaults — and must not regress:
"""

from __future__ import annotations

import pytest

from trendscout.dedupe import name_similarity, normalize_name, representative, slug
from trendscout.domain import domain_allowed
from trendscout.fx import reset_rates, set_rates_for_tests, usd_price
from trendscout.scoring import contains_phrase, engagement_score
from trendscout.suppliers import filter_and_rank, normalize_result, rank_score


# ── Domain safety ───────────────────────────────────────────────────────────


def test_allowlisted_marketplace_passes():
    assert domain_allowed("https://www.aliexpress.com/item/123.html")


def test_subdomains_pass():
    assert domain_allowed("https://m.aliexpress.com/item/1")
    assert domain_allowed("https://item.alibaba.com/x")


def test_suffix_spoofs_blocked():
    assert not domain_allowed("https://evilaliexpress.com/x")
    assert not domain_allowed("https://aliexpress.com.evil.com/x")


def test_retailers_denied_incl_subdomains():
    assert not domain_allowed("https://smile.amazon.com/dp/X")
    assert not domain_allowed("https://www.target.com/p/x")
    assert not domain_allowed("https://walmart.com/ip/x")
    assert not domain_allowed("https://www.bestbuy.com/x")


def test_creator_storefronts_denied():
    assert not domain_allowed("https://mystore.myshopify.com/p/1")
    assert not domain_allowed("https://stan.store/x")
    assert not domain_allowed("https://beacons.ai/x")
    assert not domain_allowed("https://linktr.ee/x")
    assert not domain_allowed("https://poshmark.com/listing/x")
    assert not domain_allowed("https://depop.com/x")


def test_garbage_urls_fail_closed():
    assert not domain_allowed("not a url")
    assert not domain_allowed("https://")
    assert not domain_allowed("")


# ── FX: never guess ─────────────────────────────────────────────────────────


def test_usd_passes_through_with_no_rates():
    assert usd_price(12.4, "USD", None) == 12.4


def test_non_usd_without_rates_is_unknown():
    assert usd_price(720, "CNY", None) is None


def test_non_usd_converts_via_rate_table():
    assert usd_price(720, "CNY", {"CNY": 7.2}) == pytest.approx(100)


def test_unknown_currency_with_rates_is_unknown():
    assert usd_price(50, "XYZ", {"CNY": 7.2}) is None


def test_unpriced_is_unknown():
    assert usd_price(0, "USD", None) is None
    assert usd_price(5, "CNY", None) is None


# ── Ranking: rating*sold/price on USD, honest zeros ─────────────────────────


def sup3(url, price, rating, sold, currency="USD", price_usd=None):
    return {
        "supplier_name": "S", "supplier_domain": "d", "supplier_url": url,
        "price": price, "currency": currency, "moq": 1,
        "shipping_time": "7-15 days", "rating": rating, "sold_count": sold,
        "rank_score": 0,
        "price_usd": price_usd if price_usd is not None else (price if currency == "USD" else None),
    }


def test_rank_formula_exact():
    assert rank_score(sup3("https://x", 10, 4, 500)) == 200


def test_unpriced_ranks_last_not_first():
    assert rank_score(sup3("https://x", 0, 5, 9999)) == 0


def test_missing_rating_or_sold_ranks_last():
    assert rank_score(sup3("https://x", 10, 0, 0)) == 0


def test_rank_keys_on_price_usd():
    assert rank_score(sup3("https://x", 720, 4.8, 5000, "CNY", 100)) == 240
    assert rank_score(sup3("https://x", 720, 4.8, 5000, "CNY", None)) == 0


def test_top3_order_and_dedupe_and_denied_filtered():
    ranked = filter_and_rank(
        [
            sup3("https://www.aliexpress.com/item/a", 10, 4, 500),      # 200 -> #2
            sup3("https://www.amazon.com/dp/B0X", 1, 5, 99999),         # denied
            sup3("https://www.aliexpress.com/item/b", 10, 5, 1000),     # 500 -> #1
            sup3("https://cjdropshipping.com/product/p-x", 5, 4, 200),  # 160 -> #3
            sup3("https://www.aliexpress.com/item/c", 10, 1, 10),       # cut by top-3
            sup3("https://www.aliexpress.com/item/b", 10, 5, 1000),     # duplicate URL
        ]
    )
    assert all("amazon" not in m["supplier_url"] for m in ranked)
    assert len(ranked) == 3
    assert ranked[0]["supplier_url"].endswith("/b")
    assert ranked[1]["supplier_url"].endswith("/a")
    assert "cjdropshipping" in ranked[2]["supplier_url"]
    assert sum(1 for m in ranked if m["supplier_url"].endswith("/b")) == 1  # URL deduped
    assert ranked[0]["rank_score"] == 1  # normalized for display


def test_fx_flips_rank_order():
    ranked = filter_and_rank(
        [
            sup3("https://www.aliexpress.com/item/usd", 200, 5, 8000),            # $200 -> 200
            sup3("https://www.1688.com/offer/cny.html", 720, 4.8, 5000, "CNY"),   # ¥720 -> $100 -> 240
        ],
        rates={"CNY": 7.2},
    )
    assert "1688" in ranked[0]["supplier_url"]
    assert ranked[0]["price_usd"] == pytest.approx(100)
    assert ranked[1]["price_usd"] == pytest.approx(200)


def test_unconvertible_non_usd_ranks_last():
    ranked = filter_and_rank(
        [
            sup3("https://www.aliexpress.com/item/usd", 200, 5, 8000),
            sup3("https://www.1688.com/offer/cny.html", 720, 4.8, 5000, "CNY"),
        ],
        rates=None,
    )
    assert "aliexpress" in ranked[0]["supplier_url"]
    assert ranked[0]["rank_score"] == 1
    assert ranked[1]["rank_score"] == 0


def test_normalize_result_honest_defaults():
    norm = normalize_result(
        {
            "url": "https://www.aliexpress.com/item/1.html",
            "price": 89, "currency": "cny",
            "rating": 4.8, "soldCount": 2000, "moq": 2, "shippingTime": "10-20 days",
        }
    )
    assert norm["price"] == 89
    assert norm["currency"] == "CNY"
    assert norm["rating"] == 4.8 and norm["sold_count"] == 2000
    missing = normalize_result({"url": "https://www.aliexpress.com/item/2.html"})
    assert missing["rating"] == 0 and missing["sold_count"] == 0  # never fabricated


def test_rate_cache_serves_injected_snapshot():
    from trendscout.fx import get_usd_rates

    set_rates_for_tests({"CNY": 7.2})
    try:
        assert get_usd_rates() == {"CNY": 7.2}
    finally:
        reset_rates()


# ── Scoring + dedupe (pure locks) ──────────────────────────────────────────


def test_engagement_score_weights():
    assert engagement_score({"views": 1, "likes": 1, "comments": 1, "shares": 1, "sold_count": 1}) == 35


def test_contains_phrase_word_boundary():
    assert contains_phrase("portable neck fan cooler", "fan")
    assert not contains_phrase("fantastic product", "fan")


def test_normalize_name_drops_filler():
    assert normalize_name("The BEST!! Portable Neck Fan") == "portable neck fan"


def test_name_similarity_bounds():
    assert name_similarity("Portable Neck Fan", "portable neck fan cooler") > 0.72
    assert name_similarity("Sunset Lamp", "Car Seat Gap Filler") < 0.3


def test_representative_prefers_clean_titles():
    noisy = {"product_name": "I found this amazing product on tiktok and it changed my life honestly"}
    clean = {"product_name": "Portable Neck Fan"}
    assert representative([noisy, clean]) is clean


def test_slug_truncation_keeps_ids_distinct():
    long_a = "a very long product name that definitely exceeds the forty eight character limit for sure aaa"
    long_b = "a very long product name that definitely exceeds the forty eight character limit for sure bbb"
    assert slug(long_a) != slug(long_b)
    assert len(slug(long_a).split("-")[-1]) == 4  # hash suffix when truncated


# ── first-run growth fallback: new arrivals rank on VOLUME, not zero-growth ─


def _new_arrival(views, platforms, key, now):
    from trendscout.scoring import engagement_score

    em = {"views": views, "likes": views // 10, "comments": views // 100,
          "shares": views // 200, "sold": 0}
    return {
        "id": f"row-{key}", "canonical_key": key, "canonical_name": f"Product {key}",
        "keyword": "test keyword", "engagement_metrics": em, "platforms": set(platforms),
        "first_seen_ts": now, "content_links": ["https://www.tiktok.com/@x/video/1"],
        "thumbnail_image_url": "",
        # baseline seeded at first sight == current engagement (run-1 reality)
        "items": [{"id": f"row-{key}", "baseline_engagement_score": round(engagement_score(em))}],
    }


def test_first_run_new_arrivals_can_pass_threshold_on_volume():
    """Run #1 must NOT yield an empty review sheet: rows whose baselines were
    seeded in the same run are ranked on engagement volume."""
    import time

    from trendscout.scoring import score_products

    now = time.time()
    rows = [
        _new_arrival(500_000, ["tiktok", "instagram", "pinterest"], "a", now),
        _new_arrival(200_000, ["tiktok", "reddit"], "b", now),
    ]
    out = score_products(rows, [], threshold=0.5, top_n=20, now=now)
    assert len(out) >= 1  # the 3-platform arrival clears 0.5 on volume+cross
    assert out[0]["scores"]["total"] >= 0.5


def test_stale_flat_rows_still_score_zero_growth():
    """Rows first seen >1 day ago with no growth since baseline keep growth 0
    (volume must not resurrect stagnant products forever)."""
    import time

    from trendscout.scoring import engagement_score, score_products

    now = time.time()
    em = {"views": 500_000, "likes": 50_000, "comments": 5_000, "shares": 2_500, "sold": 0}
    stale = {
        "id": "row-s", "canonical_key": "s", "canonical_name": "Stale", "keyword": "k",
        "engagement_metrics": em, "platforms": {"tiktok", "instagram", "pinterest"},
        "first_seen_ts": now - 3 * 86400, "content_links": ["https://x/1"],
        "thumbnail_image_url": "",
        "items": [{"id": "row-s", "baseline_engagement_score": round(engagement_score(em))}],
    }
    out = score_products([stale], [], threshold=0.0, top_n=20, now=now)
    assert out[0]["scores"]["engagement_growth_rate"] == 0.0
