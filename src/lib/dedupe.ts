// Stage 2 — Deduplication & scoring.
// Dedup: perceptual thumbnail hash (DCT pHash, Hamming distance) + fuzzy
// product name matching (token Jaccard × Levenshtein), since the same product
// shows up under different names on different platforms. Union-find clusters
// items.

import type { EngagementMetrics, MergedProduct, RawTrendItem } from "./types";
import { perceptualHash, hamming } from "./imagehash";

const FILLER = new Set([
  "free", "shipping", "hot", "sale", "new", "best", "top", "quality", "dropshipping",
  "wholesale", "drop", "ship", "official", "store", "shop", "promo", "discount",
  "2023", "2024", "2025", "2026", "for", "with", "and", "the", "a", "an", "of",
]);

export function normalizeName(name: string): string {
  return name
    .toLowerCase()
    .replace(/[\p{Emoji_Presentation}\p{Extended_Pictographic}]/gu, " ")
    .replace(/[^a-z0-9\s]/g, " ")
    .split(/\s+/)
    .filter((w) => w.length > 1 && !FILLER.has(w))
    .join(" ")
    .trim();
}

function tokens(name: string): Set<string> {
  return new Set(normalizeName(name).split(" ").filter(Boolean));
}

function jaccard(a: Set<string>, b: Set<string>): number {
  if (a.size === 0 || b.size === 0) return 0;
  let inter = 0;
  for (const t of a) if (b.has(t)) inter++;
  return inter / (a.size + b.size - inter);
}

function levenshteinRatio(a: string, b: string): number {
  if (!a || !b) return 0;
  const m = a.length;
  const n = b.length;
  if (m > 250 || n > 250) return 0;
  const dp: number[] = Array.from({ length: n + 1 }, (_, j) => j);
  for (let i = 1; i <= m; i++) {
    let prev = dp[0];
    dp[0] = i;
    for (let j = 1; j <= n; j++) {
      const tmp = dp[j];
      dp[j] = Math.min(dp[j] + 1, dp[j - 1] + 1, prev + (a[i - 1] === b[j - 1] ? 0 : 1));
      prev = tmp;
    }
  }
  return 1 - dp[n] / Math.max(m, n);
}

export function nameSimilarity(a: string, b: string): number {
  const na = normalizeName(a);
  const nb = normalizeName(b);
  return 0.55 * jaccard(tokens(a), tokens(b)) + 0.45 * levenshteinRatio(na, nb);
}

interface HashedItem {
  item: RawTrendItem;
  hash: string | null;
}

/** Exact similarity from precomputed forms (no re-normalizing per pair). */
function simFrom(normA: string, toksA: Set<string>, normB: string, toksB: Set<string>): number {
  return 0.55 * jaccard(toksA, toksB) + 0.45 * levenshteinRatio(normA, normB);
}

/**
 * Upper bound on nameSimilarity from sizes alone: Jaccard ≤ min/max (token
 * counts), Levenshtein ratio ≤ 1 − |Δlen|/max(len). Pairs whose bound can't
 * clear a gate are skipped outright — identical clustering, but the O(n²)
 * scan stops paying a Levenshtein DP per pair (matters at live-feed scale).
 */
function simUpperBound(sizeA: number, sizeB: number, lenA: number, lenB: number): number {
  const smax = Math.max(sizeA, sizeB);
  const jacUB = smax ? Math.min(sizeA, sizeB) / smax : 0;
  const lmax = Math.max(lenA, lenB);
  const levUB = lmax ? 1 - (lmax - Math.min(lenA, lenB)) / lmax : 0;
  return 0.55 * jacUB + 0.45 * levUB;
}

function fnv1a(s: string): string {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0).toString(36).slice(0, 4);
}

function slug(name: string): string {
  const base = normalizeName(name).replace(/\s+/g, "-");
  if (!base) return "product";
  // Truncation must not merge two different products into one candidate id —
  // append a stable hash suffix whenever the name is cut.
  return base.length <= 48 ? base : `${base.slice(0, 48)}-${fnv1a(base)}`;
}

/**
 * Representative item for a cluster. The chosen name becomes the candidate's
 * display name AND the Shopify import title, so UGC/Reddit title paragraphs
 * must not win: prefer names that look like product titles (≤ 8 words,
 * ≤ 48 chars), longest of those (most descriptive); if none qualify, take the
 * shortest raw name (least noise).
 */
function representative(group: RawTrendItem[]): RawTrendItem {
  const isClean = (n: string) => n.trim().split(/\s+/).length <= 8 && n.length <= 48;
  return [...group].sort((a, b) => {
    const ac = isClean(a.product_name);
    const bc = isClean(b.product_name);
    if (ac !== bc) return ac ? -1 : 1;
    return ac
      ? b.product_name.length - a.product_name.length // clean: longest wins
      : a.product_name.length - b.product_name.length; // noisy: shortest wins
  })[0];
}

function sumMetrics(items: RawTrendItem[]): EngagementMetrics {
  const total: EngagementMetrics = { views: 0, likes: 0, comments: 0, shares: 0, sold_count: 0 };
  for (const i of items) {
    total.views = (total.views ?? 0) + (i.engagement_metrics.views ?? 0);
    total.likes = (total.likes ?? 0) + (i.engagement_metrics.likes ?? 0);
    total.comments = (total.comments ?? 0) + (i.engagement_metrics.comments ?? 0);
    total.shares = (total.shares ?? 0) + (i.engagement_metrics.shares ?? 0);
    total.sold_count = (total.sold_count ?? 0) + (i.engagement_metrics.sold_count ?? 0);
  }
  return total;
}

/** Merge near-identical products across platforms into clusters. */
export async function mergeRawItems(items: RawTrendItem[]): Promise<MergedProduct[]> {
  const hashed: HashedItem[] = [];
  const hashMemo = new Map<string, string | null>();
  for (const item of items) {
    // Prefer the hash computed at ingest (Stage 1); only hash on the fly for
    // rows that predate the field.
    if (item.image_hash) {
      hashed.push({ item, hash: item.image_hash });
      continue;
    }
    if (!hashMemo.has(item.thumbnail_image_url)) {
      hashMemo.set(item.thumbnail_image_url, await perceptualHash(item.thumbnail_image_url));
    }
    hashed.push({ item, hash: hashMemo.get(item.thumbnail_image_url)! });
  }

  // Union-find over the two link rules:
  //   · fuzzy name match: exact similarity ≥ 0.72
  //   · same photo: perceptual-hash Hamming ≤ 12 (realistic thumb crops/trim)
  //     AND name similarity ≥ 0.3
  // Upper-bound pruning skips pairs that provably can't link (same clusters).
  const norms = hashed.map((h) => normalizeName(h.item.product_name));
  const toks = norms.map((n) => new Set(n.split(" ").filter(Boolean)));
  const parent = hashed.map((_, i) => i);
  const find = (x: number): number => (parent[x] === x ? x : (parent[x] = find(parent[x])));
  const union = (a: number, b: number) => {
    const ra = find(a);
    const rb = find(b);
    if (ra !== rb) parent[rb] = ra;
  };
  for (let i = 0; i < hashed.length; i++) {
    for (let j = i + 1; j < hashed.length; j++) {
      if (find(i) === find(j)) continue;
      const ub = simUpperBound(toks[i].size, toks[j].size, norms[i].length, norms[j].length);
      if (ub < 0.3) continue; // neither rule can link these two
      const hashClose =
        hashed[i].hash !== null &&
        hashed[j].hash !== null &&
        hamming(hashed[i].hash as string, hashed[j].hash as string) <= 12;
      const nameWorthy = ub >= 0.72;
      if (!hashClose && !nameWorthy) continue;
      const sim = simFrom(norms[i], toks[i], norms[j], toks[j]);
      if ((nameWorthy && sim >= 0.72) || (hashClose && sim >= 0.3)) union(i, j);
    }
  }

  const groups = new Map<number, RawTrendItem[]>();
  for (let i = 0; i < hashed.length; i++) {
    const root = find(i);
    const arr = groups.get(root) ?? [];
    arr.push(hashed[i].item);
    groups.set(root, arr);
  }

  const merged: MergedProduct[] = [];
  for (const group of groups.values()) {
    // Representative name: clean product titles beat UGC paragraphs (see
    // representative() — the name flows into the Shopify import title).
    const rep = representative(group);
    // Prefer the cleanest (shortest) search keyword in the cluster — post
    // titles (Reddit) are noisy and rarely match trend-signal keywords.
    const keyword = group
      .map((i) => i.keyword?.trim())
      .filter((k): k is string => Boolean(k))
      .sort((a, b) => a.length - b.length)[0];
    const platforms = [...new Set(group.map((i) => i.source_platform))];
    const content_links = group
      .map((i) => ({ platform: i.source_platform, url: i.content_url }))
      .filter((l, idx, arr) => arr.findIndex((x) => x.url === l.url) === idx);
    const dates = group.map((i) => new Date(i.date_first_seen).getTime());
    const scrapes = group.map((i) => new Date(i.date_scraped).getTime());
    merged.push({
      canonical_key: slug(rep.product_name),
      canonical_name: rep.product_name,
      thumbnail_image_url: rep.thumbnail_image_url,
      items: group,
      platforms,
      content_links,
      engagement_metrics: sumMetrics(group),
      seller_info: group.find((i) => i.seller_info)?.seller_info,
      keyword: keyword ?? rep.product_name.toLowerCase(),
      first_seen: new Date(Math.min(...dates)).toISOString(),
      last_seen: new Date(Math.max(...scrapes)).toISOString(),
    });
  }
  return merged;
}
