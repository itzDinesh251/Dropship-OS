// Airtable mirror — appends each pipeline run to the tables named in the spec:
//   "Raw_Trend_Feed"      (Stage 1 output)
//   "Scored_Candidates"   (Stage 2+3 output, incl. supplier_N_link / supplier_N_price)
// Only active when AIRTABLE_API_KEY + AIRTABLE_BASE_ID are set; failures never
// break the pipeline.

import { config } from "./env";
import type { RawTrendItem, ScoredCandidate } from "./types";

const API = "https://api.airtable.com/v0";

function enabled(): boolean {
  return Boolean(config.airtable.apiKey && config.airtable.baseId);
}

async function airtableRequest(
  table: string,
  method: "POST" | "PATCH",
  body: unknown,
): Promise<void> {
  const res = await fetch(`${API}/${config.airtable.baseId}/${encodeURIComponent(table)}`, {
    method,
    headers: {
      Authorization: `Bearer ${config.airtable.apiKey}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(15_000),
  });
  if (!res.ok) {
    throw new Error(`Airtable ${table} ${method} failed: ${res.status} ${await res.text()}`);
  }
}

export async function mirrorRawItems(items: RawTrendItem[]): Promise<void> {
  if (!enabled() || items.length === 0) return;
  try {
    await airtableRequest("Raw_Trend_Feed", "POST", {
      records: items.map((i) => ({
        fields: {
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
        },
      })),
    });
  } catch (err) {
    console.warn("[airtable] mirrorRawItems:", err);
  }
}

export async function mirrorCandidates(cands: ScoredCandidate[]): Promise<void> {
  if (!enabled() || cands.length === 0) return;
  try {
    await airtableRequest("Scored_Candidates", "POST", {
      records: cands.map((c) => {
        // Flattened supplier slots per spec: supplier_1_link, supplier_1_price, …
        const supplierFields: Record<string, unknown> = {};
        c.suppliers.slice(0, 3).forEach((s, i) => {
          supplierFields[`supplier_${i + 1}_link`] = s.supplier_url;
          // Comparison price: USD-normalized when FX is known, raw otherwise —
          // the formula ranks on USD, so the export should compare on USD too.
          supplierFields[`supplier_${i + 1}_price`] = s.price_usd ?? s.price;
          supplierFields[`supplier_${i + 1}_name`] = s.supplier_name;
          supplierFields[`supplier_${i + 1}_moq`] = s.moq;
        });
        return {
          fields: {
            product_name: c.product_name,
            platforms: c.platforms.join(", "),
            content_url: c.content_links[0]?.url ?? "",
            score: c.scores.total,
            engagement_growth_rate: c.scores.engagement_growth_rate,
            cross_platform_mentions: c.scores.cross_platform_mentions,
            google_trends_momentum: c.scores.google_trends_momentum,
            thumbnail_image_url: c.thumbnail_image_url,
            status: c.status,
            date_scored: c.date_scored,
            ...supplierFields,
          },
        };
      }),
    });
  } catch (err) {
    console.warn("[airtable] mirrorCandidates:", err);
  }
}
