// Instagram / Facebook Ads: currently-running ads with high engagement via the
// Minea ad-spy API (preferred) or the Apify Facebook Ads Library scraper,
// including the ad creative link/video.

import type { DiscoverResult } from "./index";
import { config } from "../env";
import { runApifyActor, asNum, asStr } from "./apify";
import { generateDemoRawItems, demoRunIndex } from "../demo/seed";
import type { RawTrendItem } from "../types";

export async function discoverMetaAds(runId: string): Promise<DiscoverResult> {
  if (!config.apify.token && !config.mineaApiKey) {
    return {
      items: generateDemoRawItems(demoRunIndex()).filter((i) => i.source_key === "meta-ads"),
      signals: [],
      mode: "demo",
    };
  }
  const now = new Date().toISOString();
  const items: RawTrendItem[] = [];

  if (config.mineaApiKey) {
    // Minea ad-spy: top-engagement running ads, dropshipping filter.
    const res = await fetch("https://api.minea.com/v1/ads/search", {
      method: "POST",
      headers: { Authorization: `Bearer ${config.mineaApiKey}`, "Content-Type": "application/json" },
      body: JSON.stringify({ platform: ["facebook", "instagram"], sort: "engagement", active: true, limit: 30 }),
      signal: AbortSignal.timeout(30_000),
    });
    if (res.ok) {
      const data = (await res.json()) as { data?: Record<string, unknown>[] };
      for (const [i, r] of (data.data ?? []).entries()) {
        items.push(mineaRowToItem(r, i, runId, now));
      }
    }
  }

  if (items.length === 0 && config.apify.token) {
    const rows = await runApifyActor(config.apify.actors["meta-ads"], {
      searchTerms: ["dropshipping", "winning product"],
      country: "US",
      maxItems: 30,
      activeStatus: "ACTIVE",
    });
      rows.forEach((r, i) => {
        const likes = asNum(r.likes ?? r.reactionsCount ?? r.totalReactionCount);
        const comments = asNum(r.comments ?? r.commentsCount);
        const shares = asNum(r.shares ?? r.sharesCount);
        const snap = r.snapshot as Record<string, unknown> | undefined;
        const images = snap?.images as Record<string, unknown>[] | undefined;
        items.push({
          id: `meta:${asStr(r.adArchiveID ?? r.adId ?? r.id, `row-${i}`)}`,
          run_id: runId,
          product_name: asStr(r.title ?? r.pageName ?? r.adTitle, "Meta ad product"),
          source_platform: asStr(r.publisherPlatform, "").includes("instagram") ? "IG" : "FB Ads",
          source_key: "meta-ads",
          content_url: asStr(snap?.link ?? r.linkAd ?? r.url ?? r.adSnapshotUrl),
          engagement_metrics: { views: asNum(r.impressions ?? r.impressionsText), likes, comments, shares },
          thumbnail_image_url: asStr(
            r.thumbnailUrl ?? images?.[0]?.original_image_url ?? r.imageUrl,
          ),
        seller_info: asStr(r.pageName ?? r.sellerName),
        keyword: asStr(r.title ?? r.pageName),
        date_scraped: now,
        date_first_seen: asStr(r.startDate ? new Date(asNum(r.startDate) * 1000).toISOString() : now, now),
        baseline_engagement_score: likes * 0.1 + comments * 0.4 + shares * 0.3,
      });
    });
  }
  return { items, signals: [], mode: "live" };
}

function mineaRowToItem(r: Record<string, unknown>, i: number, runId: string, now: string): RawTrendItem {
  const likes = asNum(r.likes ?? r.like_count);
  return {
    id: `minea:${asStr(r.id ?? r.ad_id, `row-${i}`)}`,
    run_id: runId,
    product_name: asStr(r.product_name ?? r.ad_name ?? r.title, "Minea ad product"),
    source_platform: asStr(r.social_network, "facebook") === "instagram" ? "IG" : "FB Ads",
    source_key: "meta-ads",
    content_url: asStr(r.ad_url ?? r.link ?? r.creative_url),
    engagement_metrics: {
      views: asNum(r.impressions ?? r.views),
      likes,
      comments: asNum(r.comments ?? r.comment_count),
      shares: asNum(r.shares ?? r.share_count),
    },
    thumbnail_image_url: asStr(r.thumbnail_url ?? r.creative_thumbnail ?? r.image_url),
    seller_info: asStr(r.seller ?? r.page_name ?? r.shop_name),
    keyword: asStr(r.product_name ?? r.ad_name),
    date_scraped: now,
    date_first_seen: asStr(r.first_seen ?? now, now),
    baseline_engagement_score: likes * 0.1,
  };
}
