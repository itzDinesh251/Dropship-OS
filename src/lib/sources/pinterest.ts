// Pinterest Trends: trending search terms via the Pinterest Trends API v5
// (or the Apify Pinterest scraper as fallback).
//
// Real v5 endpoint (verified against developers.pinterest.com docs):
//   GET /v5/trends/keywords/{region}/top/{trend_type}
//   e.g. /v5/trends/keywords/US/top/growing?limit=50
//   trend_type ∈ growing | monthly | yearly | seasonal
// Response: { trends: [{ keyword, pct_growth_wow, pct_growth_mom, pct_growth_yoy, time_series }] }
// where time_series is weekly relative search volume normalized to 0–100.

import type { DiscoverResult } from "./index";
import { config } from "../env";
import { runApifyActor, asNum, asStr, stableId, safeIsoDate } from "./apify";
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
    try {
      const res = await fetch(
        "https://api.pinterest.com/v5/trends/keywords/US/top/growing?limit=50",
        {
          headers: { Authorization: `Bearer ${config.pinterestAccessToken}` },
          signal: AbortSignal.timeout(20_000),
        },
      );
      if (res.ok) {
        const data = (await res.json()) as { trends?: Record<string, unknown>[] };
        for (const t of data.trends ?? []) {
          const kw = asStr(t.keyword ?? t.name).toLowerCase().trim();
          if (!kw) continue;
          // Momentum: prefer week-over-week search growth; fall back to the
          // last value of the 0–100 time series, then month-over-month.
          const series = t.time_series as number[] | undefined;
          const momentum = Math.min(
            100,
            Math.max(
              0,
              Math.round(
                asNum(t.pct_growth_wow, asNum(series?.[series.length - 1], asNum(t.pct_growth_mom, 50))),
              ),
            ),
          );
          signals.push({ keyword: kw, momentum, source: "Pinterest Trends API", date: now });
        }
      } else {
        console.warn("[pinterest] trends API:", res.status, await res.text());
      }
    } catch (err) {
      console.warn("[pinterest] trends API:", err);
    }
  }

  if (config.apify.token) {
    const rows = await runApifyActor(config.apify.actors.pinterest, {
      search: "trending products",
      maxPins: 30,
      sort: "repins",
    });
    rows.forEach((r) => {
      const saves = asNum(r.saves ?? r.repins ?? r.saveCount);
      items.push({
        id: stableId("pin", r),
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
        date_first_seen: safeIsoDate(r.createdAt ?? r.createTime, now),
        baseline_engagement_score: 0,
      });
    });
  }

  return { items, signals: signals.length ? signals : demoTrendSignals(), mode: "live" };
}
