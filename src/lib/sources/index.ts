// Stage 1 — Discovery source registry.
// Daily: TikTok/Shop. Weekly: Meta Ads, Pinterest, Trends, Reddit.
// Each source maps its API payload into the unified RawTrendItem schema and
// falls back to the demo feed when no scraper credential is configured.

import type { RawTrendItem, SourceKey, TrendSignal } from "../types";
import { config, pipelineMode } from "../env";
import {
  generateDemoRawItems,
  demoTrendSignals,
  demoRunIndex,
  bumpDemoRunIndex,
} from "../demo/seed";
import { runApifyActor, asNum, asStr } from "./apify";
import { discoverTikTok } from "./tiktok";
import { discoverMetaAds } from "./meta-ads";
import { discoverPinterest } from "./pinterest";
import { discoverTrends } from "./trends";
import { discoverReddit } from "./reddit";

export interface SourceMeta {
  key: SourceKey;
  label: string;
  platform: string;
  frequency: "daily" | "weekly";
  tool: string;
}

export const SOURCES: SourceMeta[] = [
  { key: "tiktok", label: "TikTok Shop / Creative Center", platform: "TikTok", frequency: "daily", tool: "Apify · tiktok-shop-scraper" },
  { key: "meta-ads", label: "Instagram + Facebook Ads", platform: "IG / FB Ads", frequency: "weekly", tool: "Minea API / Apify · facebook-ads-library-scraper" },
  { key: "pinterest", label: "Pinterest Trends", platform: "Pinterest", frequency: "weekly", tool: "Pinterest Trends API / Apify" },
  { key: "trends", label: "Amazon Movers & Shakers + Google Trends", platform: "Amazon / Google Trends", frequency: "weekly", tool: "Apify · google-trends-scraper" },
  { key: "reddit", label: "Reddit niche subreddits", platform: "Reddit", frequency: "weekly", tool: "Apify · reddit-scraper / PRAW" },
];

export interface DiscoverResult {
  items: RawTrendItem[];
  signals: TrendSignal[];
  mode: "demo" | "live";
  error?: string;
}

export async function discover(sourceKey: SourceKey, runId: string): Promise<DiscoverResult> {
  const mode = pipelineMode();
  const impls: Record<SourceKey, (runId: string) => Promise<DiscoverResult>> = {
    tiktok: discoverTikTok,
    "meta-ads": discoverMetaAds,
    pinterest: discoverPinterest,
    trends: discoverTrends,
    reddit: discoverReddit,
  };
  try {
    return await impls[sourceKey](runId);
  } catch (err) {
    const error = err instanceof Error ? err.message : String(err);
    if (mode === "live") {
      // NEVER mix synthetic rows into a live feed — just record the failure and
      // keep the pipeline alive with the other sources.
      return { items: [], signals: [], mode: "live", error };
    }
    return {
      items: generateDemoRawItems(demoRunIndex()).filter((i) => i.source_key === sourceKey),
      signals: sourceKey === "trends" ? demoTrendSignals() : [],
      mode: "demo",
      error,
    };
  }
}

export { config, runApifyActor, asNum, asStr, generateDemoRawItems, demoTrendSignals, demoRunIndex, bumpDemoRunIndex };
