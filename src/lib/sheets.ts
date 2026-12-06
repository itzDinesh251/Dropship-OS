// Google Sheets mirror — satisfies the spec output "append each run's results
// to a GOOGLE SHEET / Airtable table named Raw_Trend_Feed".
//
// Zero-infra setup: create a Google Sheet with tabs `Raw_Trend_Feed` and
// `Scored_Candidates`, attach an Apps Script doPost that appends JSON rows
// (see README), and set GOOGLE_SHEETS_WEBHOOK_URL to its web-app URL.
// Failures never break the pipeline.

import { config } from "./env";
import type { RawTrendItem, ScoredCandidate } from "./types";

async function push(table: string, rows: Record<string, unknown>[]): Promise<void> {
  if (!config.sheetsWebhook || rows.length === 0) return;
  try {
    const res = await fetch(config.sheetsWebhook, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ table, rows }),
      signal: AbortSignal.timeout(15_000),
    });
    if (!res.ok) console.warn(`[sheets] ${table}: HTTP ${res.status}`);
  } catch (err) {
    console.warn(`[sheets] ${table}:`, err);
  }
}

export async function mirrorSheetsRawItems(items: RawTrendItem[]): Promise<void> {
  await push(
    "Raw_Trend_Feed",
    items.map((i) => ({
      product_name: i.product_name,
      source_platform: i.source_platform,
      content_url: i.content_url,
      views: i.engagement_metrics.views ?? 0,
      likes: i.engagement_metrics.likes ?? 0,
      comments: i.engagement_metrics.comments ?? 0,
      shares: i.engagement_metrics.shares ?? 0,
      sold_count: i.engagement_metrics.sold_count ?? 0,
      thumbnail_image_url: i.thumbnail_image_url,
      seller_info: i.seller_info ?? "",
      date_scraped: i.date_scraped,
    })),
  );
}

export async function mirrorSheetsCandidates(cands: ScoredCandidate[]): Promise<void> {
  await push(
    "Scored_Candidates",
    cands.map((c) => {
      const supplierFields: Record<string, unknown> = {};
      c.suppliers.slice(0, 3).forEach((s, i) => {
        supplierFields[`supplier_${i + 1}_link`] = s.supplier_url;
        supplierFields[`supplier_${i + 1}_price`] = s.price;
        supplierFields[`supplier_${i + 1}_name`] = s.supplier_name;
      });
      return {
        product_name: c.product_name,
        platforms: c.platforms.join(", "),
        content_url: c.content_links[0]?.url ?? "",
        score: c.scores.total,
        engagement_growth_rate: c.scores.engagement_growth_rate,
        cross_platform_mentions: c.scores.cross_platform_mentions,
        google_trends_momentum: c.scores.google_trends_momentum,
        status: c.status,
        date_scored: c.date_scored,
        ...supplierFields,
      };
    }),
  );
}
