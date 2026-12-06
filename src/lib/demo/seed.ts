// Demo discovery source: a realistic, deterministic-but-alive seed catalog used
// whenever real scraper credentials are absent. Repeated pipeline runs jitter
// engagement upward and reveal "emerging" products over time, so the dashboard
// behaves like a live feed.

import type {
  EngagementMetrics,
  Platform,
  RawTrendItem,
  SourceKey,
  SupplierMatch,
  TrendSignal,
} from "../types";

interface DemoAppearance {
  platform: Platform;
  source_key: SourceKey;
  url: string;
  seller: string;
  metrics: EngagementMetrics;
  age_days: number;
}

interface DemoProduct {
  key: string;
  name: string;
  keyword: string;
  thumb: string;
  momentum: number;
  /** run index at which this product first appears (emerging items > 0) */
  appears_at_run: number;
  appearances: DemoAppearance[];
  suppliers: SupplierMatch[];
}

const sup = (
  name: string,
  domain: string,
  url: string,
  price: number,
  moq: number,
  shipping: string,
  rating: number,
  sold: number,
): SupplierMatch => ({
  supplier_name: name,
  supplier_domain: domain,
  supplier_url: url,
  price,
  currency: "USD",
  moq,
  shipping_time: shipping,
  rating,
  sold_count: sold,
  rank_score: 0,
});

export const DEMO_PRODUCTS: DemoProduct[] = [
  {
    key: "sunset-lamp",
    name: "LED Sunset Projection Lamp",
    keyword: "sunset lamp",
    thumb: "/thumbs/sunset-lamp.jpg",
    momentum: 88,
    appears_at_run: 0,
    appearances: [
      { platform: "TikTok", source_key: "tiktok", url: "https://www.tiktok.com/@glowfinds/video/7301122345678901234", seller: "@glowfinds", metrics: { views: 4_820_000, likes: 612_000, comments: 18_400, shares: 94_000, sold_count: 21_500 }, age_days: 6 },
      { platform: "IG", source_key: "meta-ads", url: "https://www.instagram.com/reel/CxRt8nA2pQk/", seller: "@home.aesthetic.finds", metrics: { views: 1_240_000, likes: 148_000, comments: 6_100, shares: 22_800 }, age_days: 5 },
      { platform: "Pinterest", source_key: "pinterest", url: "https://www.pinterest.com/pin/884211347700123456/", seller: "Cozy Room Ideas", metrics: { views: 890_000, likes: 61_000, shares: 40_200 }, age_days: 8 },
    ],
    suppliers: [
      sup("Shenzhen Glow Tech Store", "aliexpress.com", "https://www.aliexpress.com/item/1005006123456789.html", 6.82, 1, "7-15 days", 4.8, 42_300),
      sup("CJ Sunset Lamp SKU-LP88", "cjdropshipping.com", "https://cjdropshipping.com/product/p-sunset-lamp-p-88.html", 7.45, 1, "6-12 days", 4.7, 18_900),
      sup("Guangzhou Home Glow Co.", "alibaba.com", "https://www.alibaba.com/product-detail/sunset-projection-lamp_1600987654321.html", 5.9, 50, "15-30 days", 4.6, 120_000),
      sup("Amazon Retail Listing", "amazon.com", "https://www.amazon.com/dp/B0DEMO0001", 16.99, 1, "2 days", 4.5, 8_000),
    ],
  },
  {
    key: "mini-blender",
    name: "Portable USB Juicer Blender",
    keyword: "portable blender",
    thumb: "/thumbs/mini-blender.jpg",
    momentum: 76,
    appears_at_run: 0,
    appearances: [
      { platform: "TikTok", source_key: "tiktok", url: "https://www.tiktok.com/@kitchenhackz/video/7309988776655443322", seller: "@kitchenhackz", metrics: { views: 3_150_000, likes: 388_000, comments: 12_900, shares: 61_000, sold_count: 34_800 }, age_days: 7 },
      { platform: "FB Ads", source_key: "meta-ads", url: "https://www.facebook.com/ads/library/?id=7712345678901234", seller: "BlendGo Ads", metrics: { views: 2_050_000, likes: 96_000, comments: 8_400, shares: 31_200 }, age_days: 6 },
      { platform: "Reddit", source_key: "reddit", url: "https://www.reddit.com/r/CoolGadgetsPhone/comments/1a2b3c/portable_blender_that_actually_works/", seller: "u/dealhunter_22", metrics: { views: 420_000, likes: 24_800, comments: 3_100, shares: 5_600 }, age_days: 9 },
      { platform: "Amazon", source_key: "trends", url: "https://www.amazon.com/dp/B0DEMO5555", seller: "Amazon Movers & Shakers", metrics: { views: 145_000, likes: 11_200, comments: 1_700, sold_count: 7_600 }, age_days: 5 },
    ],
    suppliers: [
      sup("Ningbo Kitchen Direct", "aliexpress.com", "https://www.aliexpress.com/item/1005007987654321.html", 8.35, 1, "8-16 days", 4.7, 65_100),
      sup("CJ Portable Juicer A1", "cjdropshipping.com", "https://cjdropshipping.com/product/p-portable-juicer-a1.html", 9.1, 1, "6-12 days", 4.8, 27_400),
      sup("Zendrop Home & Kitchen", "zendrop.com", "https://www.zendrop.com/product/portable-juicer-blender/", 10.25, 1, "5-10 days", 4.6, 9_800),
      sup("Walmart Marketplace Copy", "walmart.com", "https://www.walmart.com/ip/DEMO-BLENDER-0002", 19.88, 1, "3 days", 4.4, 4_100),
    ],
  },
  {
    key: "neck-fan",
    name: "Bladeless Portable Neck Fan",
    keyword: "neck fan",
    thumb: "/thumbs/neck-fan.jpg",
    momentum: 71,
    appears_at_run: 0,
    appearances: [
      { platform: "TikTok", source_key: "tiktok", url: "https://www.tiktok.com/@summerdumps/video/7312233445566778899", seller: "@summerdumps", metrics: { views: 2_640_000, likes: 301_000, comments: 9_800, shares: 48_700, sold_count: 17_200 }, age_days: 5 },
      { platform: "IG", source_key: "meta-ads", url: "https://www.instagram.com/reel/CyWs4bL9Za1/", seller: "@cool.gear.daily", metrics: { views: 780_000, likes: 71_000, comments: 2_900, shares: 12_400 }, age_days: 4 },
      { platform: "Amazon", source_key: "trends", url: "https://www.amazon.com/dp/B0DEMO3333", seller: "Amazon Movers & Shakers", metrics: { views: 98_000, likes: 7_400, comments: 1_200, sold_count: 5_200 }, age_days: 4 },
    ],
    suppliers: [
      sup("Shenzhen Breeze Electronics", "aliexpress.com", "https://www.aliexpress.com/item/1005005554443332.html", 7.15, 1, "7-14 days", 4.6, 38_700),
      sup("Spocket Summer Catalog", "spocket.co", "https://app.spocket.co/products/bladeless-neck-fan", 11.4, 1, "4-9 days", 4.7, 6_200),
      sup("Yiwu Fan Factory", "1688.com", "https://detail.1688.com/offer/7788990011223344.html", 4.6, 100, "20-35 days", 4.5, 210_000),
    ],
  },
  {
    key: "heatless-curlers",
    name: "Heatless Curling Rod Headband",
    keyword: "heatless curls",
    thumb: "/thumbs/heatless-curlers.jpg",
    momentum: 92,
    appears_at_run: 0,
    appearances: [
      { platform: "TikTok", source_key: "tiktok", url: "https://www.tiktok.com/@hairtok.hacks/video/7322334455667788990", seller: "@hairtok.hacks", metrics: { views: 6_900_000, likes: 1_020_000, comments: 27_600, shares: 188_000, sold_count: 52_400 }, age_days: 8 },
      { platform: "IG", source_key: "meta-ads", url: "https://www.instagram.com/reel/CzAb12Cd3Ef/", seller: "@beauty.hacks.daily", metrics: { views: 2_210_000, likes: 264_000, comments: 9_100, shares: 44_600 }, age_days: 7 },
      { platform: "Pinterest", source_key: "pinterest", url: "https://www.pinterest.com/pin/991234567890123456/", seller: "Hair Hacks Board", metrics: { views: 1_450_000, likes: 112_000, shares: 71_300 }, age_days: 10 },
      { platform: "Reddit", source_key: "reddit", url: "https://www.reddit.com/r/HaircareScience/comments/2b3c4d/heatless_curling_rod_review/", seller: "u/curlygirl_nz", metrics: { views: 310_000, likes: 19_400, comments: 2_700, shares: 4_100 }, age_days: 11 },
    ],
    suppliers: [
      sup("Yiwu Beauty Tools Co.", "aliexpress.com", "https://www.aliexpress.com/item/1005001112223334.html", 2.15, 1, "10-20 days", 4.8, 96_500),
      sup("CJ Heatless Curler Set", "cjdropshipping.com", "https://cjdropshipping.com/product/p-heatless-curler-set.html", 2.9, 1, "6-12 days", 4.9, 41_200),
      sup("Spocket Beauty Finds", "spocket.co", "https://app.spocket.co/products/heatless-curling-headband", 4.2, 1, "4-8 days", 4.7, 11_800),
      sup("Creator Storefront (excluded)", "myshopify.com", "https://beauty-finds-247.myshopify.com/products/heatless-curls", 14.99, 1, "5-7 days", 4.9, 2_300),
    ],
  },
  {
    key: "pet-brush",
    name: "Self-Cleaning Pet Grooming Brush",
    keyword: "pet grooming brush",
    thumb: "/thumbs/pet-brush.jpg",
    momentum: 64,
    appears_at_run: 0,
    appearances: [
      { platform: "FB Ads", source_key: "meta-ads", url: "https://www.facebook.com/ads/library/?id=8823456789012345", seller: "PetJoy Direct", metrics: { views: 1_820_000, likes: 84_000, comments: 11_200, shares: 27_900 }, age_days: 7 },
      { platform: "Reddit", source_key: "reddit", url: "https://www.reddit.com/r/dogs/comments/3c4d5e/best_deshedding_brush_i_have_found/", seller: "u/goldenmom_42", metrics: { views: 260_000, likes: 31_600, comments: 4_800, shares: 7_200 }, age_days: 12 },
      { platform: "TikTok", source_key: "tiktok", url: "https://www.tiktok.com/@pets.of.tiktok/video/7333445566778899001", seller: "@pets.of.tiktok", metrics: { views: 1_460_000, likes: 188_000, comments: 7_300, shares: 33_500, sold_count: 12_900 }, age_days: 6 },
    ],
    suppliers: [
      sup("Ningbo Pet Supplies", "aliexpress.com", "https://www.aliexpress.com/item/1005006667778889.html", 3.4, 1, "9-18 days", 4.7, 55_800),
      sup("CJ Pet Grooming SKU", "cjdropshipping.com", "https://cjdropshipping.com/product/p-self-cleaning-brush.html", 4.05, 1, "6-12 days", 4.8, 22_100),
      sup("Alibaba Pet Factory", "alibaba.com", "https://www.alibaba.com/product-detail/self-cleaning-pet-brush_1600112233445.html", 2.6, 200, "20-30 days", 4.5, 320_000),
    ],
  },
  {
    key: "sunrise-alarm",
    name: "Sunrise Alarm Clock Wake-Up Light",
    keyword: "sunrise alarm clock",
    thumb: "/thumbs/sunrise-alarm.jpg",
    momentum: 58,
    appears_at_run: 0,
    appearances: [
      { platform: "Pinterest", source_key: "pinterest", url: "https://www.pinterest.com/pin/772345678901234567/", seller: "Bedroom Ideas", metrics: { views: 640_000, likes: 48_000, shares: 29_500 }, age_days: 9 },
      { platform: "IG", source_key: "meta-ads", url: "https://www.instagram.com/reel/CzZy98XwVuT/", seller: "@morningroutine.hq", metrics: { views: 520_000, likes: 44_000, comments: 1_800, shares: 9_300 }, age_days: 6 },
      { platform: "Reddit", source_key: "reddit", url: "https://www.reddit.com/r/BuyItForLife/comments/4d5e6f/wake_up_light_that_isnt_a_gimmick/", seller: "u/insomniac_sam", metrics: { views: 190_000, likes: 14_200, comments: 2_200, shares: 3_000 }, age_days: 13 },
    ],
    suppliers: [
      sup("Shenzhen Sunrise Tech", "aliexpress.com", "https://www.aliexpress.com/item/1005009998887776.html", 12.6, 1, "10-18 days", 4.6, 21_400),
      sup("Zendrop Wellness Picks", "zendrop.com", "https://www.zendrop.com/product/sunrise-wake-up-light/", 15.9, 1, "5-10 days", 4.5, 5_600),
      sup("Guangzhou Light Factory", "1688.com", "https://detail.1688.com/offer/6655443322110099.html", 8.2, 100, "20-35 days", 4.4, 88_000),
    ],
  },
  {
    key: "seat-gap-filler",
    name: "Car Seat Gap Filler Organizer",
    keyword: "seat gap filler",
    thumb: "/thumbs/seat-gap-filler.jpg",
    momentum: 61,
    appears_at_run: 0,
    appearances: [
      { platform: "TikTok", source_key: "tiktok", url: "https://www.tiktok.com/@car.hacks.daily/video/7344556677889900112", seller: "@car.hacks.daily", metrics: { views: 2_180_000, likes: 246_000, comments: 8_900, shares: 52_300, sold_count: 26_700 }, age_days: 5 },
      { platform: "FB Ads", source_key: "meta-ads", url: "https://www.facebook.com/ads/library/?id=9934567890123456", seller: "AutoTidy Store", metrics: { views: 940_000, likes: 39_000, comments: 5_600, shares: 14_800 }, age_days: 6 },
    ],
    suppliers: [
      sup("Xiamen Auto Accessories", "aliexpress.com", "https://www.aliexpress.com/item/1005002223334445.html", 5.25, 1, "8-16 days", 4.6, 47_900),
      sup("CJ Car Organizer", "cjdropshipping.com", "https://cjdropshipping.com/product/p-seat-gap-organizer.html", 6.1, 1, "6-12 days", 4.7, 15_300),
      sup("Alibaba Auto Trim Factory", "alibaba.com", "https://www.alibaba.com/product-detail/car-seat-gap-filler_1600556677889.html", 3.8, 300, "25-40 days", 4.5, 510_000),
    ],
  },
  {
    key: "star-projector",
    name: "Galaxy Star Projector Night Light",
    keyword: "star projector",
    thumb: "/thumbs/star-projector.jpg",
    momentum: 82,
    appears_at_run: 0,
    appearances: [
      { platform: "TikTok", source_key: "tiktok", url: "https://www.tiktok.com/@room.makeover/video/7355667788990011223", seller: "@room.makeover", metrics: { views: 5_420_000, likes: 702_000, comments: 21_100, shares: 129_000, sold_count: 38_600 }, age_days: 7 },
      { platform: "IG", source_key: "meta-ads", url: "https://www.instagram.com/reel/CzQ1w2E3r4t/", seller: "@vibes.room", metrics: { views: 1_630_000, likes: 171_000, comments: 5_400, shares: 28_700 }, age_days: 5 },
      { platform: "Pinterest", source_key: "pinterest", url: "https://www.pinterest.com/pin/663456789012345678/", seller: "Room Decor Inspo", metrics: { views: 1_020_000, likes: 79_000, shares: 52_600 }, age_days: 9 },
      { platform: "Amazon", source_key: "trends", url: "https://www.amazon.com/dp/B0DEMO7777", seller: "Amazon Movers & Shakers", metrics: { views: 210_000, likes: 16_400, comments: 2_100, sold_count: 9_800 }, age_days: 4 },
    ],
    suppliers: [
      sup("Shenzhen Galaxy Lights", "aliexpress.com", "https://www.aliexpress.com/item/1005003334445556.html", 10.9, 1, "9-17 days", 4.8, 72_600),
      sup("CJ Galaxy Projector Pro", "cjdropshipping.com", "https://cjdropshipping.com/product/p-galaxy-projector-pro.html", 12.35, 1, "6-12 days", 4.8, 29_800),
      sup("Spocket Home Decor", "spocket.co", "https://app.spocket.co/products/galaxy-star-projector", 16.5, 1, "4-8 days", 4.6, 8_900),
      sup("Target Retail (excluded)", "target.com", "https://www.target.com/p/DEMO-PROJECTOR-0004", 29.99, 1, "2 days", 4.5, 3_200),
    ],
  },
  // ── Emerging products, revealed on later runs ──
  {
    key: "magnetic-holder",
    name: "Magnetic MagSafe Car Phone Mount",
    keyword: "magsafe car mount",
    thumb: "/thumbs/magnetic-holder.jpg",
    momentum: 69,
    appears_at_run: 1,
    appearances: [
      { platform: "TikTok", source_key: "tiktok", url: "https://www.tiktok.com/@techthatworks/video/7366778899001122334", seller: "@techthatworks", metrics: { views: 1_890_000, likes: 214_000, comments: 6_700, shares: 41_200, sold_count: 19_400 }, age_days: 3 },
      { platform: "IG", source_key: "meta-ads", url: "https://www.instagram.com/reel/CzPo98Iu7Yg/", seller: "@gear.edc", metrics: { views: 610_000, likes: 58_000, comments: 2_100, shares: 10_800 }, age_days: 2 },
    ],
    suppliers: [
      sup("Shenzhen Magnet Tech", "aliexpress.com", "https://www.aliexpress.com/item/1005004445556667.html", 4.85, 1, "8-15 days", 4.7, 33_200),
      sup("CJ MagSafe Mount", "cjdropshipping.com", "https://cjdropshipping.com/product/p-magsafe-car-mount.html", 5.6, 1, "6-12 days", 4.7, 12_100),
    ],
  },
  {
    key: "pet-paw-cleaner",
    name: "Portable Dog Paw Cleaner Cup",
    keyword: "paw cleaner",
    thumb: "/thumbs/pet-brush.jpg",
    momentum: 66,
    appears_at_run: 2,
    appearances: [
      { platform: "Reddit", source_key: "reddit", url: "https://www.reddit.com/r/dogs/comments/5e6f7a/paw_cleaner_cup_life_changing/", seller: "u/muddy_paws_dad", metrics: { views: 145_000, likes: 18_900, comments: 2_400, shares: 3_800 }, age_days: 2 },
      { platform: "TikTok", source_key: "tiktok", url: "https://www.tiktok.com/@dogmomhacks/video/7377889900112233445", seller: "@dogmomhacks", metrics: { views: 980_000, likes: 121_000, comments: 4_900, shares: 26_400, sold_count: 8_700 }, age_days: 2 },
    ],
    suppliers: [
      sup("Yiwu Pet Gadgets", "aliexpress.com", "https://www.aliexpress.com/item/1005005556667778.html", 3.15, 1, "10-18 days", 4.6, 27_600),
      sup("CJ Paw Cleaner Cup", "cjdropshipping.com", "https://cjdropshipping.com/product/p-paw-cleaner-cup.html", 3.85, 1, "6-12 days", 4.7, 9_400),
    ],
  },
  {
    key: "ice-roller",
    name: "Stainless Steel Ice Face Roller",
    keyword: "ice roller face",
    thumb: "/thumbs/heatless-curlers.jpg",
    momentum: 73,
    appears_at_run: 3,
    appearances: [
      { platform: "IG", source_key: "meta-ads", url: "https://www.instagram.com/reel/CzN87UyT6Re/", seller: "@skincare.tools", metrics: { views: 720_000, likes: 82_000, comments: 3_200, shares: 15_100 }, age_days: 1 },
      { platform: "Pinterest", source_key: "pinterest", url: "https://www.pinterest.com/pin/554567890123456789/", seller: "Skincare Routine", metrics: { views: 380_000, likes: 29_000, shares: 18_400 }, age_days: 1 },
    ],
    suppliers: [
      sup("Guangzhou Beauty Steel", "aliexpress.com", "https://www.aliexpress.com/item/1005006667778880.html", 4.4, 1, "9-16 days", 4.7, 19_800),
      sup("Zendrop Beauty", "zendrop.com", "https://www.zendrop.com/product/ice-face-roller/", 6.75, 1, "5-10 days", 4.6, 4_300),
    ],
  },
];

/** Deterministic pseudo-random in [0,1) from a string seed. */
function rand(seed: string): number {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return ((h >>> 0) % 10_000) / 10_000;
}

/** Demo feed clock: each pipeline run advances the index (drives growth + emerging items). */
export function demoRunIndex(): number {
  const g = globalThis as unknown as { __demoRunIdx?: number };
  return g.__demoRunIdx ?? 0;
}

export function bumpDemoRunIndex(): number {
  const g = globalThis as unknown as { __demoRunIdx?: number };
  g.__demoRunIdx = (g.__demoRunIdx ?? 0) + 1;
  return g.__demoRunIdx;
}

function jitter(value: number, seed: string, runIdx: number, growthPerRun = 0.07): number {
  const noise = 1 + (rand(seed) - 0.5) * 0.06;
  return Math.round(value * (1 + runIdx * growthPerRun) * noise);
}

/** All trend signals (Google Trends momentum per product keyword). */
export function demoTrendSignals(): TrendSignal[] {
  const now = new Date().toISOString();
  return DEMO_PRODUCTS.map((p) => ({
    keyword: p.keyword,
    momentum: Math.min(99, Math.round(p.momentum + rand(p.key + "mom") * 4)),
    source: "Google Trends + Amazon Movers & Shakers",
    date: now,
  }));
}

/**
 * Generate this run's Raw_Trend_Feed rows from the demo catalog.
 * Items beyond their `appears_at_run` gate show up with fresh ages, so the
 * feed keeps producing "new" candidates on subsequent runs.
 */
export function generateDemoRawItems(runIdx: number): RawTrendItem[] {
  const items: RawTrendItem[] = [];
  const now = Date.now();
  for (const p of DEMO_PRODUCTS) {
    if (runIdx < p.appears_at_run) continue;
    const fresh = p.appears_at_run > 0 && runIdx === p.appears_at_run;
    for (const a of p.appearances) {
      const ageDays = fresh ? Math.min(a.age_days, 2) : a.age_days;
      const metrics: EngagementMetrics = {
        views: jitter(a.metrics.views ?? 0, `${p.key}${a.platform}v`, runIdx),
        likes: jitter(a.metrics.likes ?? 0, `${p.key}${a.platform}l`, runIdx),
        comments: jitter(a.metrics.comments ?? 0, `${p.key}${a.platform}c`, runIdx),
        shares: jitter(a.metrics.shares ?? 0, `${p.key}${a.platform}s`, runIdx),
        sold_count: jitter(a.metrics.sold_count ?? 0, `${p.key}${a.platform}d`, runIdx),
      };
      const firstSeen = new Date(now - ageDays * 86_400_000).toISOString();
      items.push({
        id: `demo:${p.key}:${a.platform}`,
        run_id: `run-demo-${runIdx}`,
        product_name: p.name,
        source_platform: a.platform,
        source_key: a.source_key,
        content_url: a.url,
        engagement_metrics: metrics,
        thumbnail_image_url: p.thumb,
        seller_info: a.seller,
        keyword: p.keyword,
        date_scraped: new Date(now).toISOString(),
        date_first_seen: firstSeen,
        // Baseline ~55% of the initial (pre-jitter) engagement score — same
        // weights as scoring.engagementScore so growth curves stay coherent.
        baseline_engagement_score: Math.round(
          ((a.metrics.views ?? 0) +
            (a.metrics.likes ?? 0) * 2 +
            (a.metrics.comments ?? 0) * 4 +
            (a.metrics.shares ?? 0) * 3 +
            (a.metrics.sold_count ?? 0) * 25) * 0.55,
        ),
      });
    }
  }
  return items;
}

/** Demo reverse-image-search results for a product (incl. retail hits to filter out). */
export function demoSuppliersFor(canonicalKeyOrName: string, runIdx: number): SupplierMatch[] {
  const product =
    DEMO_PRODUCTS.find((p) => p.key === canonicalKeyOrName) ??
    DEMO_PRODUCTS.find((p) =>
      p.name.toLowerCase().includes(canonicalKeyOrName.toLowerCase().split("-")[0]),
    ) ??
    DEMO_PRODUCTS[0];
  return product.suppliers.map((s) => ({
    ...s,
    price: Math.round(s.price * (1 + (rand(s.supplier_domain + canonicalKeyOrName) - 0.5) * 0.06) * 100) / 100,
    sold_count: jitter(s.sold_count, s.supplier_url + canonicalKeyOrName, runIdx, 0.05),
  }));
}
