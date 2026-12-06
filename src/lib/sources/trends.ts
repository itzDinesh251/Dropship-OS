// Amazon Movers & Shakers + Google Trends: cross-check momentum / search demand.
// Produces TrendSignals (0-100 momentum per keyword) consumed by Stage 2
// scoring, plus raw demand rows in the unified schema.

import type { DiscoverResult } from "./index";
import { config } from "../env";
import { runApifyActor, asNum, asStr } from "./apify";
import { generateDemoRawItems, demoRunIndex, demoTrendSignals } from "../demo/seed";
import type { RawTrendItem, TrendSignal } from "../types";

export async function discoverTrends(runId: string): Promise<DiscoverResult> {
  if (!config.apify.token) {
    return {
      items: generateDemoRawItems(demoRunIndex()).filter((i) => i.source_key === "trends"),
      signals: demoTrendSignals(),
      mode: "demo",
    };
  }
  const now = new Date().toISOString();
  const signals: TrendSignal[] = [];
  const items: RawTrendItem[] = [];

  try {
    const rows = await runApifyActor(config.apify.actors.trends, {
      keywords: ["portable blender", "sunset lamp", "heatless curls", "star projector", "neck fan"],
      geo: "US",
      timeframe: "now 7-d",
    });
    rows.forEach((r) => {
      const kw = asStr(r.keyword ?? r.query ?? r.searchTerm).toLowerCase();
      if (!kw) return;
      const avg = asNum(r.average ?? r.value ?? r.interest, 50);
      signals.push({ keyword: kw, momentum: Math.min(100, Math.round(avg)), source: "Google Trends", date: now });
    });
  } catch (err) {
    console.warn("[trends] google trends actor:", err);
  }

  // Amazon Movers & Shakers rank deltas as demand rows
  if (config.apify.token) {
    try {
      const rows = await runApifyActor(config.apify.actors.trends, {
        category: "movers-and-shakers",
        domain: "www.amazon.com",
        maxItems: 20,
      });
      rows.forEach((r, i) => {
        items.push({
          id: `amzn:${asStr(r.asin ?? r.id, `row-${i}`)}`,
          run_id: runId,
          product_name: asStr(r.title ?? r.productName, "Amazon Movers & Shakers item"),
          source_platform: "Amazon",
          source_key: "trends",
          content_url: asStr(r.url ?? r.productUrl),
          engagement_metrics: {
            views: asNum(r.reviewsCount),
            likes: asNum(r.rating, 0) * 20,
            sold_count: asNum(r.soldRecently ?? r.monthlySales),
          },
          thumbnail_image_url: asStr(r.thumbnail ?? r.image),
          seller_info: asStr(r.seller ?? r.brand),
          keyword: asStr(r.title ?? r.keyword),
          date_scraped: now,
          date_first_seen: now,
          baseline_engagement_score: 0,
        });
      });
    } catch (err) {
      console.warn("[trends] amazon movers actor:", err);
    }
  }

  return { items, signals: signals.length ? signals : demoTrendSignals(), mode: "live" };
}
