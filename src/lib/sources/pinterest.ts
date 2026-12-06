// Pinterest Trends: trending search terms via the Pinterest Trends API
// (or the Apify Pinterest scraper as fallback).

import type { DiscoverResult } from "./index";
import { config } from "../env";
import { runApifyActor, asNum, asStr } from "./apify";
import { generateDemoRawItems, demoRunIndex, demoTrendSignals } from "../demo/seed";
import type { RawTrendItem, TrendSignal } from "../types";

export async function discoverPinterest(runId: string): Promise<DiscoverResult> {
  if (!config.apify.token && !config.pinterestAccessToken) {
    return {
      items: generateDemoRawItems(demoRunIndex()).filter((i) => i.source_key === "pinterest"),
      signals: [],
      mode: "demo",
    };
  }
  const now = new Date().toISOString();
  const items: RawTrendItem[] = [];
  const signals: TrendSignal[] = [];

  if (config.pinterestAccessToken) {
    const res = await fetch("https://api.pinterest.com/v5/trends/keywords/latest?region=US", {
      headers: { Authorization: `Bearer ${config.pinterestAccessToken}` },
      signal: AbortSignal.timeout(20_000),
    });
    if (res.ok) {
      const data = (await res.json()) as { trends?: Record<string, unknown>[] };
      for (const t of data.trends ?? []) {
        const kw = asStr(t.keyword ?? t.name);
        if (!kw) continue;
        signals.push({ keyword: kw.toLowerCase(), momentum: asNum(t.growth_percentage ?? t.score, 50), source: "Pinterest Trends API", date: now });
      }
    }
  }

  if (config.apify.token) {
    const rows = await runApifyActor(config.apify.actors.pinterest, {
      search: "trending products",
      maxPins: 30,
      sort: "repins",
    });
    rows.forEach((r, i) => {
      const saves = asNum(r.saves ?? r.repins ?? r.saveCount);
      items.push({
        id: `pin:${asStr(r.id ?? r.pinId, `row-${i}`)}`,
        run_id: runId,
        product_name: asStr(r.title ?? r.description ?? "Pinterest trend"),
        source_platform: "Pinterest",
        source_key: "pinterest",
        content_url: asStr(r.link ?? r.url ?? r.pinUrl),
        engagement_metrics: {
          views: asNum(r.impressions ?? r.views),
          likes: asNum(r.reactions ?? r.likes),
          shares: saves,
          comments: asNum(r.comments),
        },
        thumbnail_image_url: asStr(r.imageUrl ?? r.image ?? r.thumbnail),
        seller_info: asStr(r.boardName ?? r.pinnerName),
        keyword: asStr(r.title ?? r.keyword),
        date_scraped: now,
        date_first_seen: now,
        baseline_engagement_score: saves * 0.3,
      });
    });
  }

  return { items, signals: signals.length ? signals : demoTrendSignals(), mode: "live" };
}
