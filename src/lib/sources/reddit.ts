// Reddit niche subreddits: top posts/comments mentioning product
// recommendations (Apify Reddit scraper; PRAW-compatible mapping).

import type { DiscoverResult } from "./index";
import { config } from "../env";
import { runApifyActor, asNum, asStr } from "./apify";
import { generateDemoRawItems, demoRunIndex } from "../demo/seed";
import type { RawTrendItem } from "../types";

const SUBREDDITS = "CoolGadgetsPhone,BuyItForLife,HaircareScience,dogs,CoolGadgetsPhone,shutupandtakemymoney";

export async function discoverReddit(runId: string): Promise<DiscoverResult> {
  if (!config.apify.token) {
    return {
      items: generateDemoRawItems(demoRunIndex()).filter((i) => i.source_key === "reddit"),
      signals: [],
      mode: "demo",
    };
  }
  const rows = await runApifyActor(config.apify.actors.reddit, {
    startUrls: SUBREDDITS.split(",").map((s) => `https://www.reddit.com/r/${s}/top/?t=week`),
    sort: "top",
    time: "week",
    maxItems: 40,
    maxComments: 20,
    searchComments: true,
  });
  const now = new Date().toISOString();
  const items: RawTrendItem[] = rows.map((r, i) => ({
    id: `reddit:${asStr(r.id ?? r.postId, `row-${i}`)}`,
    run_id: runId,
    product_name: asStr(r.productName ?? r.title, "Reddit product mention"),
    source_platform: "Reddit",
    source_key: "reddit",
    content_url: asStr(r.url ?? r.postUrl ?? r.link),
    engagement_metrics: {
      views: asNum(r.viewCount ?? r.upvotes ?? r.ups),
      likes: asNum(r.upvotes ?? r.ups ?? r.score),
      comments: asNum(r.numberOfComments ?? r.numComments ?? r.comments),
      shares: asNum(r.crossposts),
    },
    thumbnail_image_url: asStr(r.thumbnailUrl ?? r.imageUrl ?? ""),
    seller_info: asStr(r.authorName ?? r.author, "u/"),
    keyword: asStr(r.title),
    date_scraped: now,
    date_first_seen: asStr(r.createdUtc ? new Date(asNum(r.createdUtc) * 1000).toISOString() : now, now),
    baseline_engagement_score: asNum(r.upvotes ?? r.ups ?? 0) * 0.2,
  }));
  return { items, signals: [], mode: "live" };
}
