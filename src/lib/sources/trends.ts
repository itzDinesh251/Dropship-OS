// Amazon Movers & Shakers + Google Trends: cross-check momentum / search demand.
// Produces TrendSignals (0-100 momentum per keyword) consumed by Stage 2
// scoring, plus Amazon demand rows in the unified schema.
//
// Two distinct Apify actors are used (the Google Trends actor must NOT be asked
// for Amazon data — it would ignore such input and return wrong rows):
//   · config.apify.actors.trends   → Google Trends interest per keyword
//   · config.apify.actors.amazon   → Amazon demand cross-check (junglee~amazon-crawler)

import type { DiscoverResult } from "./index";
import { config } from "../env";
import { runApifyActor, asNum, asStr, stableId, safeIsoDate } from "./apify";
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

  // 1) Google Trends interest (0-100) per tracked keyword.
  try {
    const rows = await runApifyActor(config.apify.actors.trends, {
      keywords: ["portable blender", "sunset lamp", "heatless curls", "star projector", "neck fan"],
      geo: "US",
      timeframe: "now 7-d",
    });
    rows.forEach((r) => {
      const kw = asStr(r.keyword ?? r.query ?? r.searchTerm).toLowerCase().trim();
      if (!kw) return;
      const avg = asNum(r.average ?? r.value ?? r.interest, 50);
      signals.push({ keyword: kw, momentum: Math.min(100, Math.round(avg)), source: "Google Trends", date: now });
    });
  } catch (err) {
    console.warn("[trends] google trends actor:", err);
  }

  // 2) Amazon demand cross-check ("Movers & Shakers" proxy): top products for
  //    the rising keywords, with review counts / recent sales as demand proof.
  if (signals.length > 0) {
    try {
      const keywords = signals
        .slice()
        .sort((a, b) => b.momentum - a.momentum)
        .slice(0, 5)
        .map((s) => s.keyword);
      const rows = await runApifyActor(config.apify.actors.amazon, {
        searchKeywords: keywords.join(", "),
        countryCode: "US",
        maxItems: 20,
        sortBy: "relevanceblender",
      });
      rows.forEach((r) => {
        items.push({
          id: stableId("amzn", r),
          run_id: runId,
          product_name: asStr(r.title ?? r.productName, "Amazon demand cross-check item"),
          source_platform: "Amazon",
          source_key: "trends",
          content_url: asStr(r.url ?? r.productUrl),
          engagement_metrics: {
            views: asNum(r.reviewsCount ?? r.reviews),
            likes: asNum(r.rating, 0) * 20,
            sold_count: asNum(r.soldRecently ?? r.monthlySales),
          },
          thumbnail_image_url: asStr(
            r.thumbnail ?? r.image ?? (r.images as string[] | undefined)?.[0],
          ),
          seller_info: asStr(r.seller ?? r.brand),
          keyword: asStr(r.title),
          date_scraped: now,
          date_first_seen: safeIsoDate(r.firstSeen ?? r.dateFirstAvailable, now),
          baseline_engagement_score: 0,
        });
      });
    } catch (err) {
      console.warn("[trends] amazon actor:", err);
    }
  }

  return { items, signals: signals.length ? signals : demoTrendSignals(), mode: "live" };
}
