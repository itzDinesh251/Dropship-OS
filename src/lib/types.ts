// ─── TrendScout unified data schema ────────────────────────────────────────
// One schema across every discovery source, per the pipeline spec:
// { product_name, source_platform, content_url, engagement_metrics,
//   thumbnail_image_url, date_scraped }

export type Platform =
  | "TikTok"
  | "IG"
  | "FB Ads"
  | "Pinterest"
  | "Reddit"
  | "Amazon"
  | "Google Trends";

export type SourceKey = "tiktok" | "meta-ads" | "pinterest" | "trends" | "reddit";

export interface EngagementMetrics {
  views?: number;
  likes?: number;
  comments?: number;
  shares?: number;
  sold_count?: number;
}

/** Stage 1 output — one row in "Raw_Trend_Feed". */
export interface RawTrendItem {
  id: string;
  run_id: string;
  product_name: string;
  source_platform: Platform;
  source_key: SourceKey;
  /** DIRECT link to the video/reel/ad/post/discussion (proof of demand). */
  content_url: string;
  engagement_metrics: EngagementMetrics;
  /** For reverse image search in Stage 3. */
  thumbnail_image_url: string;
  seller_info?: string;
  /** Search keyword used for Google Trends cross-check. */
  keyword?: string;
  /** aHash of thumbnail_image_url, computed at ingest (avoids re-hashing every run). */
  image_hash?: string;
  date_scraped: string;
  /** First time this source item was seen (drives growth rate). */
  date_first_seen: string;
  /** Engagement score at first sighting (growth baseline). */
  baseline_engagement_score?: number;
}

/** Google Trends / Amazon Movers & Shakers momentum signal (0-100). */
export interface TrendSignal {
  keyword: string;
  momentum: number;
  source: string;
  date: string;
}

export interface SupplierMatch {
  supplier_name: string;
  supplier_domain: string;
  supplier_url: string;
  price: number;
  currency: string;
  moq: number;
  shipping_time: string;
  rating: number;
  sold_count: number;
  /** rating * sold_count / price (spec ranking formula), normalized 0..1 */
  rank_score: number;
  /** USD-normalized price (free FX rates). null = unpriced or unconvertible
   *  (non-USD quote with no known rate) — such rows rank last. */
  price_usd?: number | null;
  image_url?: string;
}

export type CandidateStatus = "pending" | "approved" | "rejected";

export interface ImportRecord {
  provider: string;
  external_id: string;
  url?: string;
  demo: boolean;
  payload: Record<string, unknown>;
  imported_at: string;
}

export interface ScoreBreakdown {
  engagement_growth_rate: number;
  cross_platform_mentions: number;
  google_trends_momentum: number;
  total: number;
}

/** Stage 2+3 output — one row in "Scored_Candidates". */
export interface ScoredCandidate {
  id: string;
  product_name: string;
  canonical_key: string;
  platforms: Platform[];
  content_links: { platform: Platform; url: string }[];
  thumbnail_image_url: string;
  engagement_metrics: EngagementMetrics;
  seller_info?: string;
  keyword?: string;
  scores: ScoreBreakdown;
  /** Top 3 suppliers ranked by (rating * sold_count / price). */
  suppliers: SupplierMatch[];
  status: CandidateStatus;
  import?: ImportRecord;
  merged_item_ids: string[];
  first_seen: string;
  last_seen: string;
  date_scored: string;
}

export interface RunLog {
  stage: string;
  detail: string;
  count?: number;
  ms: number;
  ok: boolean;
  error?: string;
}

export interface PipelineRun {
  id: string;
  trigger: string;
  started_at: string;
  finished_at?: string;
  mode: "demo" | "live";
  sources: SourceKey[];
  logs: RunLog[];
  stats: {
    raw_added: number;
    candidates_total: number;
    suppliers_found: number;
  };
}

export interface DigestRecord {
  id: string;
  created_at: string;
  subject: string;
  text: string;
  top_ids: string[];
  channels: { name: string; ok: boolean; detail?: string }[];
}

export interface IntegrationStatus {
  key: string;
  label: string;
  stage: string;
  live: boolean;
  detail: string;
}

export interface MergedProduct {
  canonical_key: string;
  canonical_name: string;
  thumbnail_image_url: string;
  items: RawTrendItem[];
  platforms: Platform[];
  content_links: { platform: Platform; url: string }[];
  engagement_metrics: EngagementMetrics;
  seller_info?: string;
  keyword?: string;
  first_seen: string;
  last_seen: string;
}
