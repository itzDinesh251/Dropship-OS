// Stage 3 — Auto-sourcing (supplier matching).
// Reverse image search against wholesale/dropship marketplaces ONLY.
//   ALLOW: aliexpress.com, cjdropshipping.com, spocket.co, zendrop.com,
//          1688.com, alibaba.com
//   DENY:  retailer domains (amazon.com, walmart.com, target.com, …) and
//          influencer/creator storefronts (myshopify.com, stan.store, …)
// Rank by (rating * sold_count / price), keep top 3.

import type { SupplierMatch } from "./types";
import { config, pipelineMode } from "./env";
import { demoSuppliersFor } from "./demo/seed";
import { usdPrice, getUsdRates, type FxRates } from "./fx";

export const ALLOWED_DOMAINS = [
  "aliexpress.com",
  "cjdropshipping.com",
  "spocket.co",
  "zendrop.com",
  "1688.com",
  "alibaba.com",
];

export const DENIED_DOMAINS = [
  "amazon.com",
  "walmart.com",
  "target.com",
  "ebay.com",
  "etsy.com",
  "bestbuy.com",
  "wayfair.com",
  "costco.com",
  // influencer / creator storefronts
  "myshopify.com",
  "shopify.com",
  "stan.store",
  "beacons.ai",
  "gumroad.com",
  "linktr.ee",
  "poshmark.com",
  "depop.com",
];

export function domainAllowed(url: string): boolean {
  let host: string;
  try {
    host = new URL(url).hostname.toLowerCase().replace(/^www\./, "");
  } catch {
    return false;
  }
  // Boundary-safe suffix match: "m.aliexpress.com" passes, "evilaliexpress.com"
  // and "aliexpress.com.evil.com" do not. Deny wins over allow.
  const hit = (d: string) => host === d || host.endsWith("." + d);
  if (DENIED_DOMAINS.some(hit)) return false;
  return ALLOWED_DOMAINS.some(hit);
}

/** Spec ranking: (rating * sold_count / price), computed on the USD-normalized
 *  price so mixed-currency quotes (CNY 1688 vs USD AliExpress) compare fairly.
 *  Unpriced or unconvertible prices rank LAST (0) — never fabricate. */
export function rankScore(s: SupplierMatch): number {
  const p = s.price_usd;
  if (typeof p !== "number" || !(p > 0)) return 0; // formula undefined without a USD price
  return (s.rating * s.sold_count) / p;
}

export function filterAndRank(matches: SupplierMatch[], rates: FxRates | null = null): SupplierMatch[] {
  const allowed = matches.filter((m) => domainAllowed(m.supplier_url));
  // Dedupe by URL (ignoring fragments)
  const seen = new Set<string>();
  const unique = allowed.filter((m) => {
    const k = m.supplier_url.replace(/#.*$/, "");
    if (seen.has(k)) return false;
    seen.add(k);
    return true;
  });
  // Normalize every price to USD once, centrally (adapter + demo rows alike).
  const converted = unique.map((m) => ({ ...m, price_usd: usdPrice(m.price, m.currency, rates) }));
  const scored = converted.map((m) => ({ ...m, rank_score: rankScore(m) }));
  scored.sort((a, b) => b.rank_score - a.rank_score);
  const top = scored.slice(0, 3);
  // Normalize rank_score to 0..1 for display
  const max = Math.max(1, ...top.map((t) => t.rank_score));
  return top.map((t) => ({ ...t, rank_score: Number((t.rank_score / max).toFixed(4)) }));
}

// ── Real reverse-image-search integrations ──────────────────────────────────

interface ApifyInput {
  imageUrl?: string;
  keyword?: string;
  [k: string]: unknown;
}

async function runApifyActor(actor: string, input: ApifyInput): Promise<Record<string, unknown>[]> {
  const url = `https://api.apify.com/v2/acts/${actor}/run-sync-get-dataset-items?token=${config.apify.token}`;
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
    signal: AbortSignal.timeout(90_000),
  });
  if (!res.ok) throw new Error(`Apify ${actor}: ${res.status} ${await res.text()}`);
  return (await res.json()) as Record<string, unknown>[];
}

function asNum(v: unknown, fallback = 0): number {
  const n = Number(v);
  return Number.isFinite(n) ? n : fallback;
}

function normalizeResult(r: Record<string, unknown>): SupplierMatch | null {
  const url = String(r.url ?? r.productUrl ?? r.link ?? "");
  if (!url) return null;
  let domain = "";
  try {
    domain = new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return null;
  }
  return {
    supplier_name: String(r.sellerName ?? r.supplierName ?? r.shopName ?? r.title ?? domain),
    supplier_domain: domain,
    supplier_url: url,
    price: asNum(r.price ?? r.minPrice ?? r.salePrice),
    currency: String(r.currency ?? "USD").toUpperCase(),
    moq: asNum(r.moq ?? r.minOrderQuantity, 1),
    shipping_time: String(r.shippingTime ?? r.deliveryTime ?? r.shipping ?? "7-15 days"),
    // Rank-affecting fields default to 0 (rank last) — never fabricate
    // ratings/sold counts to push a hit up the ranking.
    rating: asNum(r.rating ?? r.starRating),
    sold_count: asNum(r.soldCount ?? r.sold ?? r.orders),
    rank_score: 0,
    image_url: String(r.imageUrl ?? r.image ?? "") || undefined,
  };
}

async function searchCj(keyword: string): Promise<SupplierMatch[]> {
  if (!config.cjKey) return [];
  const res = await fetch("https://developers.cjdropshipping.com/api2.0/v1/product/list", {
    method: "POST",
    headers: { "CJ-Access-Token": config.cjKey, "Content-Type": "application/json" },
    body: JSON.stringify({ pageNum: 1, pageSize: 10, productNameEn: keyword }),
    signal: AbortSignal.timeout(20_000),
  });
  if (!res.ok) return [];
  const data = (await res.json()) as { data?: { list?: Record<string, unknown>[] } };
  return (data.data?.list ?? [])
    .map((r) =>
      normalizeResult({
        ...r,
        url: `https://cjdropshipping.com/product/p-${String(r.pid ?? "")}.html`,
        supplierName: "CJdropshipping",
      }),
    )
    .filter((x): x is SupplierMatch => x !== null);
}

/**
 * Reverse-image + keyword sourcing for one candidate.
 * Returns the top 3 ranked marketplace/dropship suppliers.
 */
export async function findSuppliers(
  canonicalKeyOrName: string,
  keyword: string,
  thumbnailUrl: string,
  runIdx = 0,
): Promise<SupplierMatch[]> {
  let matches: SupplierMatch[] = [];

  if (config.apify.token) {
    try {
      const rows = await runApifyActor(config.apify.aliexpressReverseActor, {
        imageUrl: thumbnailUrl,
        keyword,
      });
      matches.push(...rows.map(normalizeResult).filter((x): x is SupplierMatch => x !== null));
    } catch (err) {
      console.warn("[sourcing] AliExpress reverse image search:", err);
    }
  }
  if (config.cjKey) {
    try {
      matches.push(...(await searchCj(keyword)));
    } catch (err) {
      console.warn("[sourcing] CJdropshipping:", err);
    }
  }
  // Spocket / Zendrop API adapters (key-gated)
  for (const [key, base] of [
    [config.spocketKey, "https://api.spocket.co/v1/products"],
    [config.zendropKey, "https://api.zendrop.com/v1/products"],
  ] as const) {
    if (!key) continue;
    try {
      const res = await fetch(`${base}?search=${encodeURIComponent(keyword)}&limit=10`, {
        headers: { Authorization: `Bearer ${key}` },
        signal: AbortSignal.timeout(20_000),
      });
      if (res.ok) {
        const data = (await res.json()) as { data?: Record<string, unknown>[] };
        matches.push(
          ...(data.data ?? []).map(normalizeResult).filter((x): x is SupplierMatch => x !== null),
        );
      }
    } catch (err) {
      console.warn(`[sourcing] ${base}:`, err);
    }
  }

  if (matches.length === 0 && pipelineMode() === "demo") {
    // Demo mode only: curated wholesale matches, deliberately including
    // retail/creator hits so domain filtering is visible. LIVE mode must never
    // fabricate suppliers — an empty result stays empty and retries next run.
    matches = demoSuppliersFor(canonicalKeyOrName, runIdx);
  }

  // Cross-currency fairness: fetch free USD FX rates only when a non-USD quote
  // is actually present (USD passes through without any rate). On failure the
  // non-USD rows rank last — never compare raw numbers across currencies.
  const needsFx = matches.some((m) => (m.currency || "USD").toUpperCase() !== "USD");
  const rates = needsFx ? await getUsdRates() : null;
  return filterAndRank(matches, rates);
}
