// Stage 2 — Scoring.
// score = engagement_growth_rate * 0.4 + cross_platform_mentions * 0.3
//       + google_trends_momentum * 0.3
// Keep only items above SCORE_THRESHOLD, capped at TOP_N_PER_WEEK.

import type { MergedProduct, ScoreBreakdown, ScoredCandidate, TrendSignal } from "./types";
import { config } from "./env";

/** Raw engagement magnitude (weighted event score). */
export function engagementScore(m: {
  views?: number;
  likes?: number;
  comments?: number;
  shares?: number;
  sold_count?: number;
}): number {
  return (
    (m.views ?? 0) +
    (m.likes ?? 0) * 2 +
    (m.comments ?? 0) * 4 +
    (m.shares ?? 0) * 3 +
    (m.sold_count ?? 0) * 25
  );
}

function clamp01(x: number): number {
  return Math.max(0, Math.min(1, x));
}

/** Word/phrase containment: "fan" must not match "fantastic", but must match
 * "portable neck fan cooler". */
function containsPhrase(haystack: string, phrase: string): boolean {
  if (!phrase) return false;
  const esc = phrase.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return new RegExp(`(?:^|[^a-z0-9])${esc}(?:$|[^a-z0-9])`).test(haystack);
}

function trendMomentumFor(product: MergedProduct, signals: TrendSignal[]): number {
  const kw = (product.keyword ?? "").toLowerCase().trim();
  const name = product.canonical_name.toLowerCase();
  let best = 0;
  for (const s of signals) {
    const k = s.keyword.toLowerCase().trim();
    if (k.length < 3) continue; // tiny keywords would match everything
    const match =
      k === kw ||
      (kw.length >= 3 && (containsPhrase(kw, k) || containsPhrase(k, kw))) ||
      containsPhrase(name, k);
    // Multiple signals can match — take the strongest evidence, not the first.
    if (match) best = Math.max(best, clamp01(s.momentum / 100));
  }
  return best;
}

export function scoreProducts(
  products: MergedProduct[],
  signals: TrendSignal[],
  opts?: { threshold?: number; topN?: number },
): ScoredCandidate[] {
  const threshold = opts?.threshold ?? config.scoreThreshold;
  const topN = opts?.topN ?? config.topNPerWeek;

  // Cohort-normalized growth (log scale).
  // NOTE: `current` is the SUM of engagement across merged rows, so the
  // baseline must be the SUM of per-row baselines too (not an average) —
  // otherwise multi-item clusters get inflated growth.
  const rawGrowth = products.map((p) => {
    const current = engagementScore(p.engagement_metrics);
    const baseline = p.items.reduce((acc, i) => acc + (i.baseline_engagement_score ?? 0), 0);
    const days = Math.max(1, (Date.now() - new Date(p.first_seen).getTime()) / 86_400_000);
    return Math.max(0, current - baseline) / days;
  });
  // Normalize against the 90th-percentile growth, not the raw max: one runaway
  // outlier must not crush every other product's growth term.
  const sortedGrowth = [...rawGrowth].sort((a, b) => a - b);
  const ref = Math.max(1, sortedGrowth[Math.round(0.9 * (sortedGrowth.length - 1))] ?? 1);
  const norm = (g: number) => clamp01(Math.log10(1 + g) / Math.log10(1 + ref));

  const scored: ScoredCandidate[] = products.map((p, idx) => {
    const engagement_growth_rate = norm(rawGrowth[idx]);
    const cross_platform_mentions = clamp01(p.platforms.length / 3);
    const google_trends_momentum = trendMomentumFor(p, signals);
    const total = Number(
      (engagement_growth_rate * 0.4 + cross_platform_mentions * 0.3 + google_trends_momentum * 0.3).toFixed(4),
    );
    const scores: ScoreBreakdown = {
      engagement_growth_rate: Number(engagement_growth_rate.toFixed(4)),
      cross_platform_mentions: Number(cross_platform_mentions.toFixed(4)),
      google_trends_momentum: Number(google_trends_momentum.toFixed(4)),
      total,
    };
    return {
      id: `cand_${p.canonical_key}`,
      product_name: p.canonical_name,
      canonical_key: p.canonical_key,
      platforms: p.platforms,
      content_links: p.content_links,
      thumbnail_image_url: p.thumbnail_image_url,
      engagement_metrics: p.engagement_metrics,
      seller_info: p.seller_info,
      keyword: p.keyword,
      scores,
      suppliers: [],
      status: "pending",
      merged_item_ids: p.items.map((i) => i.id),
      first_seen: p.first_seen,
      last_seen: p.last_seen,
      date_scored: new Date().toISOString(),
    };
  });

  return scored
    .filter((c) => c.scores.total >= threshold)
    .sort((a, b) => b.scores.total - a.scores.total)
    .slice(0, topN);
}
