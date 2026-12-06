"""Demo discovery source: deterministic-but-alive seed catalog used whenever
real scraper credentials are absent (demo/live dual mode — carried over).
Repeated runs jitter engagement upward and reveal emerging products, so the
feed behaves like a live one. Demo suppliers deliberately include retail and
creator-storefront hits so the domain filter is visible in action.
"""

from __future__ import annotations

import json
import os
import time


def _rand(seed: str) -> float:
    h = 2166136261
    for ch in seed:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return (h % 10_000) / 10_000.0


def jitter(value: int, seed: str, run_idx: int, spread: float = 0.10) -> int:
    if value <= 0:
        return 0
    delta = (_rand(f"{seed}:{run_idx}") - 0.5) * 2 * spread
    return int(round(value * (1 + delta)))


def _sup(name, domain, url, price, moq, shipping, rating, sold, currency="USD"):
    return {
        "supplier_name": name, "supplier_domain": domain, "supplier_url": url,
        "price": price, "currency": currency, "moq": moq, "shipping_time": shipping,
        "rating": rating, "sold_count": sold, "rank_score": 0, "image_url": None,
    }


DEMO_PRODUCTS = [
    {
        "key": "sunset-lamp", "name": "LED Sunset Projection Lamp", "keyword": "sunset lamp",
        "momentum": 88, "appears_at_run": 0,
        "appearances": [
            ("TikTok", "tiktok", "https://www.tiktok.com/@glowfinds/video/7301122345678901234", "@glowfinds", {"views": 4820000, "likes": 612000, "comments": 18400, "shares": 94000, "sold_count": 21500}, 6),
            ("IG", "meta-ads", "https://www.instagram.com/reel/CxRt8nA2pQk/", "@home.aesthetic.finds", {"views": 1240000, "likes": 148000, "comments": 6100, "shares": 22800}, 5),
            ("Pinterest", "pinterest", "https://www.pinterest.com/pin/884211347700123456/", "Cozy Room Ideas", {"views": 890000, "likes": 61000, "shares": 40200}, 8),
        ],
        "suppliers": [
            _sup("Shenzhen Glow Tech Store", "aliexpress.com", "https://www.aliexpress.com/item/1005006123456789.html", 6.82, 1, "7-15 days", 4.8, 42300),
            _sup("CJ Sunset Lamp SKU-LP88", "cjdropshipping.com", "https://cjdropshipping.com/product/p-sunset-lamp-p-88.html", 7.45, 1, "6-12 days", 4.7, 18900),
            _sup("Guangzhou Home Glow Co.", "alibaba.com", "https://www.alibaba.com/product-detail/sunset-projection-lamp_1600987654321.html", 5.9, 50, "15-30 days", 4.6, 120000),
            _sup("Amazon Retail Listing", "amazon.com", "https://www.amazon.com/dp/B0DEMO0001", 16.99, 1, "2 days", 4.5, 8000),
        ],
    },
    {
        "key": "mini-blender", "name": "Portable USB Juicer Blender", "keyword": "portable blender",
        "momentum": 76, "appears_at_run": 0,
        "appearances": [
            ("TikTok", "tiktok", "https://www.tiktok.com/@kitchenhackz/video/7309988776655443322", "@kitchenhackz", {"views": 3150000, "likes": 388000, "comments": 12900, "shares": 61000, "sold_count": 34800}, 7),
            ("FB Ads", "meta-ads", "https://www.facebook.com/ads/library/?id=7712345678901234", "BlendGo Ads", {"views": 2050000, "likes": 96000, "comments": 8400, "shares": 31200}, 6),
            ("Reddit", "reddit", "https://www.reddit.com/r/CoolGadgetsPhone/comments/1a2b3c/portable_blender_that_actually_works/", "u/dealhunter_22", {"views": 420000, "likes": 24800, "comments": 3100, "shares": 5600}, 9),
            ("Amazon", "trends", "https://www.amazon.com/dp/B0DEMO5555", "Amazon Movers & Shakers", {"views": 145000, "likes": 11200, "comments": 1700, "sold_count": 7600}, 5),
        ],
        "suppliers": [
            _sup("Ningbo Kitchen Direct", "aliexpress.com", "https://www.aliexpress.com/item/1005007987654321.html", 8.35, 1, "8-16 days", 4.7, 65100),
            _sup("CJ Portable Juicer A1", "cjdropshipping.com", "https://cjdropshipping.com/product/p-portable-juicer-a1.html", 9.1, 1, "6-12 days", 4.8, 27400),
            _sup("Zendrop Home & Kitchen", "zendrop.com", "https://www.zendrop.com/product/portable-juicer-blender/", 10.25, 1, "5-10 days", 4.6, 9800),
            _sup("Walmart Marketplace Copy", "walmart.com", "https://www.walmart.com/ip/DEMO-BLENDER-0002", 19.88, 1, "3 days", 4.4, 4100),
        ],
    },
    {
        "key": "neck-fan", "name": "Bladeless Portable Neck Fan", "keyword": "neck fan",
        "momentum": 71, "appears_at_run": 0,
        "appearances": [
            ("TikTok", "tiktok", "https://www.tiktok.com/@summerdumps/video/7312233445566778899", "@summerdumps", {"views": 2640000, "likes": 301000, "comments": 9800, "shares": 48700, "sold_count": 17200}, 5),
            ("IG", "meta-ads", "https://www.instagram.com/reel/CyWs4bL9Za1/", "@cool.gear.daily", {"views": 780000, "likes": 71000, "comments": 2900, "shares": 12400}, 4),
            ("Amazon", "trends", "https://www.amazon.com/dp/B0DEMO3333", "Amazon Movers & Shakers", {"views": 98000, "likes": 7400, "comments": 1200, "sold_count": 5200}, 4),
        ],
        "suppliers": [
            _sup("Shenzhen Breeze Electronics", "aliexpress.com", "https://www.aliexpress.com/item/1005005554443332.html", 7.15, 1, "7-14 days", 4.6, 38700),
            _sup("Spocket Summer Catalog", "spocket.co", "https://app.spocket.co/products/bladeless-neck-fan", 11.4, 1, "4-9 days", 4.7, 6200),
            _sup("Yiwu Fan Factory", "1688.com", "https://detail.1688.com/offer/7788990011223344.html", 4.6, 100, "20-35 days", 4.5, 210000, currency="CNY"),
        ],
    },
    {
        "key": "heatless-curlers", "name": "Heatless Curling Rod Headband", "keyword": "heatless curls",
        "momentum": 92, "appears_at_run": 0,
        "appearances": [
            ("TikTok", "tiktok", "https://www.tiktok.com/@hairtok.hacks/video/7322334455667788990", "@hairtok.hacks", {"views": 6900000, "likes": 1020000, "comments": 27600, "shares": 188000, "sold_count": 52400}, 8),
            ("IG", "meta-ads", "https://www.instagram.com/reel/CzAb12Cd3Ef/", "@beauty.hacks.daily", {"views": 2210000, "likes": 264000, "comments": 9100, "shares": 44600}, 7),
            ("Pinterest", "pinterest", "https://www.pinterest.com/pin/991234567890123456/", "Hair Hacks Board", {"views": 1450000, "likes": 112000, "shares": 71300}, 10),
            ("Reddit", "reddit", "https://www.reddit.com/r/HaircareScience/comments/2b3c4d/heatless_curling_rod_review/", "u/curlygirl_nz", {"views": 310000, "likes": 19400, "comments": 2700, "shares": 4100}, 11),
        ],
        "suppliers": [
            _sup("Yiwu Beauty Tools Co.", "aliexpress.com", "https://www.aliexpress.com/item/1005001112223334.html", 2.15, 1, "10-20 days", 4.8, 96500),
            _sup("CJ Heatless Curler Set", "cjdropshipping.com", "https://cjdropshipping.com/product/p-heatless-curler-set.html", 2.9, 1, "6-12 days", 4.9, 41200),
            _sup("Spocket Beauty Finds", "spocket.co", "https://app.spocket.co/products/heatless-curling-headband", 4.2, 1, "4-8 days", 4.7, 11800),
            _sup("Creator Storefront (excluded)", "myshopify.com", "https://beauty-finds-247.myshopify.com/products/heatless-curls", 14.99, 1, "5-7 days", 4.9, 2300),
        ],
    },
    {
        "key": "pet-brush", "name": "Self-Cleaning Pet Grooming Brush", "keyword": "pet grooming brush",
        "momentum": 64, "appears_at_run": 0,
        "appearances": [
            ("FB Ads", "meta-ads", "https://www.facebook.com/ads/library/?id=8823456789012345", "PetJoy Direct", {"views": 1820000, "likes": 84000, "comments": 11200, "shares": 27900}, 7),
            ("Reddit", "reddit", "https://www.reddit.com/r/dogs/comments/3c4d5e/best_deshedding_brush_i_have_found/", "u/goldenmom_42", {"views": 260000, "likes": 31600, "comments": 4800, "shares": 7200}, 12),
            ("TikTok", "tiktok", "https://www.tiktok.com/@pets.of.tiktok/video/7333445566778899001", "@pets.of.tiktok", {"views": 1460000, "likes": 188000, "comments": 7300, "shares": 33500, "sold_count": 12900}, 6),
        ],
        "suppliers": [
            _sup("Ningbo Pet Supplies", "aliexpress.com", "https://www.aliexpress.com/item/1005006667778889.html", 3.4, 1, "9-18 days", 4.7, 55800),
            _sup("CJ Pet Grooming SKU", "cjdropshipping.com", "https://cjdropshipping.com/product/p-self-cleaning-brush.html", 4.05, 1, "6-12 days", 4.8, 22100),
            _sup("Alibaba Pet Factory", "alibaba.com", "https://www.alibaba.com/product-detail/self-cleaning-pet-brush_1600112233445.html", 2.6, 200, "20-30 days", 4.5, 320000),
        ],
    },
    {
        "key": "sunrise-alarm", "name": "Sunrise Alarm Clock Wake-Up Light", "keyword": "sunrise alarm clock",
        "momentum": 58, "appears_at_run": 0,
        "appearances": [
            ("Pinterest", "pinterest", "https://www.pinterest.com/pin/772345678901234567/", "Bedroom Ideas", {"views": 640000, "likes": 48000, "shares": 29500}, 9),
            ("IG", "meta-ads", "https://www.instagram.com/reel/CzZy98XwVuT/", "@morningroutine.hq", {"views": 520000, "likes": 44000, "comments": 1800, "shares": 9300}, 6),
            ("Reddit", "reddit", "https://www.reddit.com/r/BuyItForLife/comments/4d5e6f/wake_up_light_that_isnt_a_gimmick/", "u/insomniac_sam", {"views": 190000, "likes": 12100, "comments": 2200, "shares": 3000}, 13),
        ],
        "suppliers": [
            _sup("Shenzhen Sunrise Tech", "aliexpress.com", "https://www.aliexpress.com/item/1005009998887776.html", 12.6, 1, "10-18 days", 4.6, 21400),
            _sup("Zendrop Wellness Picks", "zendrop.com", "https://www.zendrop.com/product/sunrise-wake-up-light/", 15.9, 1, "5-10 days", 4.5, 5600),
            _sup("Guangzhou Light Factory", "1688.com", "https://detail.1688.com/offer/6655443322110099.html", 8.2, 100, "20-35 days", 4.4, 88000, currency="CNY"),
        ],
    },
    {
        "key": "seat-gap-filler", "name": "Car Seat Gap Filler Organizer", "keyword": "seat gap filler",
        "momentum": 61, "appears_at_run": 0,
        "appearances": [
            ("TikTok", "tiktok", "https://www.tiktok.com/@car.hacks.daily/video/7344556677889900112", "@car.hacks.daily", {"views": 2180000, "likes": 246000, "comments": 8900, "shares": 52300, "sold_count": 26700}, 5),
            ("FB Ads", "meta-ads", "https://www.facebook.com/ads/library/?id=9934567890123456", "AutoTidy Store", {"views": 940000, "likes": 39000, "comments": 5600, "shares": 14800}, 6),
        ],
        "suppliers": [
            _sup("Xiamen Auto Accessories", "aliexpress.com", "https://www.aliexpress.com/item/1005002223334445.html", 5.25, 1, "8-16 days", 4.6, 47900),
            _sup("CJ Car Organizer", "cjdropshipping.com", "https://cjdropshipping.com/product/p-seat-gap-organizer.html", 6.1, 1, "6-12 days", 4.7, 15300),
            _sup("Alibaba Auto Trim Factory", "alibaba.com", "https://www.alibaba.com/product-detail/car-seat-gap-filler_1600556677889.html", 3.8, 300, "25-40 days", 4.5, 510000),
        ],
    },
    {
        "key": "star-projector", "name": "Galaxy Star Projector Night Light", "keyword": "star projector",
        "momentum": 82, "appears_at_run": 0,
        "appearances": [
            ("TikTok", "tiktok", "https://www.tiktok.com/@room.makeover/video/7355667788990011223", "@room.makeover", {"views": 5420000, "likes": 702000, "comments": 21100, "shares": 129000, "sold_count": 38600}, 7),
            ("IG", "meta-ads", "https://www.instagram.com/reel/CzQ1w2E3r4t/", "@vibes.room", {"views": 1630000, "likes": 171000, "comments": 5400, "shares": 28700}, 5),
            ("Pinterest", "pinterest", "https://www.pinterest.com/pin/663456789012345678/", "Room Decor Inspo", {"views": 1020000, "likes": 79000, "shares": 52600}, 9),
            ("Amazon", "trends", "https://www.amazon.com/dp/B0DEMO7777", "Amazon Movers & Shakers", {"views": 210000, "likes": 16400, "comments": 2100, "sold_count": 9800}, 4),
        ],
        "suppliers": [
            _sup("Shenzhen Galaxy Lights", "aliexpress.com", "https://www.aliexpress.com/item/1005003334445556.html", 10.9, 1, "9-17 days", 4.8, 72600),
            _sup("CJ Galaxy Projector Pro", "cjdropshipping.com", "https://cjdropshipping.com/product/p-galaxy-projector-pro.html", 12.35, 1, "6-12 days", 4.8, 29800),
            _sup("Spocket Home Decor", "spocket.co", "https://app.spocket.co/products/galaxy-star-projector", 16.5, 1, "4-8 days", 4.6, 8900),
            _sup("Target Retail (excluded)", "target.com", "https://www.target.com/p/DEMO-PROJECTOR-0004", 29.99, 1, "2 days", 4.5, 3200),
        ],
    },
    {
        "key": "magnetic-holder", "name": "Magnetic MagSafe Car Phone Mount", "keyword": "magsafe car mount",
        "momentum": 69, "appears_at_run": 1,
        "appearances": [
            ("TikTok", "tiktok", "https://www.tiktok.com/@techthatworks/video/7366778899001122334", "@techthatworks", {"views": 1890000, "likes": 214000, "comments": 6700, "shares": 41200, "sold_count": 19400}, 3),
            ("IG", "meta-ads", "https://www.instagram.com/reel/CzPo98Iu7Yg/", "@gear.edc", {"views": 610000, "likes": 58000, "comments": 2100, "shares": 10800}, 2),
        ],
        "suppliers": [
            _sup("Shenzhen Magnet Tech", "aliexpress.com", "https://www.aliexpress.com/item/1005004445556667.html", 4.85, 1, "8-15 days", 4.7, 33200),
            _sup("CJ MagSafe Mount", "cjdropshipping.com", "https://cjdropshipping.com/product/p-magsafe-car-mount.html", 5.6, 1, "6-12 days", 4.7, 12100),
        ],
    },
    {
        "key": "pet-paw-cleaner", "name": "Portable Dog Paw Cleaner Cup", "keyword": "paw cleaner",
        "momentum": 66, "appears_at_run": 2,
        "appearances": [
            ("Reddit", "reddit", "https://www.reddit.com/r/dogs/comments/5e6f7a/paw_cleaner_cup_life_changing/", "u/muddy_paws_dad", {"views": 145000, "likes": 18900, "comments": 2400, "shares": 3800}, 2),
            ("TikTok", "tiktok", "https://www.tiktok.com/@dogmomhacks/video/7377889900112233445", "@dogmomhacks", {"views": 980000, "likes": 121000, "comments": 4900, "shares": 26400, "sold_count": 8700}, 2),
        ],
        "suppliers": [
            _sup("Yiwu Pet Gadgets", "aliexpress.com", "https://www.aliexpress.com/item/1005005556667778.html", 3.15, 1, "10-18 days", 4.6, 27600),
            _sup("CJ Paw Cleaner Cup", "cjdropshipping.com", "https://cjdropshipping.com/product/p-paw-cleaner-cup.html", 3.85, 1, "6-12 days", 4.7, 9400),
        ],
    },
    {
        "key": "ice-roller", "name": "Stainless Steel Ice Face Roller", "keyword": "ice roller face",
        "momentum": 73, "appears_at_run": 3,
        "appearances": [
            ("IG", "meta-ads", "https://www.instagram.com/reel/CzN87UyT6Re/", "@skincare.tools", {"views": 720000, "likes": 82000, "comments": 3200, "shares": 15100}, 1),
            ("Pinterest", "pinterest", "https://www.pinterest.com/pin/554567890123456789/", "Skincare Routine", {"views": 380000, "likes": 29000, "shares": 18400}, 1),
        ],
        "suppliers": [
            _sup("Guangzhou Beauty Tools", "aliexpress.com", "https://www.aliexpress.com/item/1005007776665554.html", 2.85, 1, "10-18 days", 4.7, 41200),
            _sup("CJ Ice Roller SKU", "cjdropshipping.com", "https://cjdropshipping.com/product/p-ice-face-roller.html", 3.5, 1, "6-12 days", 4.6, 13700),
        ],
    },
]


def demo_trend_signals() -> list:
    return [{"keyword": p["keyword"], "momentum": p["momentum"]} for p in DEMO_PRODUCTS]


def _next_run_idx(data_dir: str) -> int:
    path = os.path.join(data_dir, "demo_state.json")
    try:
        with open(path) as f:
            run_idx = int(json.load(f).get("run_idx", 0))
    except (OSError, ValueError):
        run_idx = 0
    os.makedirs(data_dir, exist_ok=True)
    with open(path, "w") as f:
        json.dump({"run_idx": run_idx + 1}, f)
    return run_idx


def generate_demo_raw_items(run_idx: int) -> list:
    items = []
    now = time.time()
    for p in DEMO_PRODUCTS:
        if run_idx < p["appears_at_run"]:
            continue
        fresh = p["appears_at_run"] > 0 and run_idx == p["appears_at_run"]
        for platform, source_key, url, seller, metrics, age_days in p["appearances"]:
            age = min(age_days, 2) if fresh else age_days
            jm = {
                k: jitter(v, f"{p['key']}{platform}{k[0]}", run_idx)
                for k, v in metrics.items()
            }
            baseline = int(
                round(
                    (
                        metrics.get("views", 0)
                        + metrics.get("likes", 0) * 2
                        + metrics.get("comments", 0) * 4
                        + metrics.get("shares", 0) * 3
                        + metrics.get("sold_count", 0) * 25
                    )
                    * 0.55
                )
            )
            items.append(
                {
                    "id": f"demo:{p['key']}:{platform}",
                    "product_name": p["name"],
                    "source_platform": platform,
                    "source_key": source_key,
                    "content_url": url,
                    "engagement_metrics": jm,
                    "thumbnail_image_url": "",
                    "seller_info": seller,
                    "keyword": p["keyword"],
                    "date_scraped": now,
                    "date_first_seen": now - age * 86400.0,
                    "image_hash": None,
                    "baseline_engagement_score": baseline,
                }
            )
    return items


def demo_suppliers_for(canonical_key_or_name: str) -> list:
    """Demo reverse-image-search results (incl. retail/creator hits to filter)."""
    key = (canonical_key_or_name or "").lower()
    product = next((p for p in DEMO_PRODUCTS if p["key"] == key), None)
    if product is None:
        first = key.split("-")[0]
        product = next(
            (p for p in DEMO_PRODUCTS if first and first in p["name"].lower()),
            DEMO_PRODUCTS[0],
        )
    return [dict(s) for s in product["suppliers"]]


def demo_state_path(data_dir: str) -> str:
    return os.path.join(data_dir, "demo_state.json")


def next_demo_run_idx(data_dir: str) -> int:
    return _next_run_idx(data_dir)
