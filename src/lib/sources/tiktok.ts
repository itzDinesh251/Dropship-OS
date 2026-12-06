// TikTok: TikTok Shop / Creative Center trending products via Apify actor
// "tiktok-shop-scraper" (product name, video URL, views, likes, comments,
// sold count, seller info).

import type { DiscoverResult } from "./index";
import { config } from "../env";
import { runApifyActor, asNum, asStr, stableId, safeIsoDate } from "./apify";
import { generateDemoRawItems, demoRunIndex } from "../demo/seed";
import type { RawTrendItem } from "../types";

export async function discoverTikTok(runId: string): Promise<DiscoverResult> {
  if (!config.apify.token) {
    return {
      items: generateDemoRawItems(demoRunIndex()).filter((i) => i.source_key === "tiktok"),
      signals: [],
      mode: "demo",
    };
  }
  const rows = await runApifyActor(config.apify.actors.tiktok, {
    searchQueries: ["trending products", "tiktok made me buy it"],
    maxItems: 40,
    sortBy: "engagement",
  });
  const now = new Date().toISOString();
  const items: RawTrendItem[] = rows.map((r) => {
    const views = asNum(r.views ?? r.playCount ?? r.videoViewCount);
    const likes = asNum(r.likes ?? r.diggCount);
    const sold = asNum(r.soldCount ?? r.sales ?? r.sold);
    return {
      id: stableId("tiktok", r),
      run_id: runId,
      product_name: asStr(r.productName ?? r.title ?? r.desc, "TikTok trending product"),
      source_platform: "TikTok",
      source_key: "tiktok",
      content_url: asStr(r.videoUrl ?? r.url ?? r.webVideoUrl, "https://www.tiktok.com/"),
      engagement_metrics: {
        views,
        likes,
        comments: asNum(r.comments ?? r.commentCount),
        shares: asNum(r.shares ?? r.shareCount),
        sold_count: sold,
      },
      thumbnail_image_url: asStr(r.thumbnailUrl ?? r.coverUrl ?? r.imageUrl),
      seller_info: asStr(
        r.sellerName ?? r.authorName ?? (r.seller as Record<string, unknown> | undefined)?.name,
      ),
      keyword: asStr(r.keyword ?? r.productName ?? r.title),
      date_scraped: now,
      date_first_seen: safeIsoDate(r.createTime ?? r.create_time, now),
      // Baseline 0 ⇒ growth = observed engagement velocity until history accrues
      // across runs (appendRawItems preserves the original baseline on refresh).
      baseline_engagement_score: 0,
    };
  });
  return { items, signals: [], mode: "live" };
}
