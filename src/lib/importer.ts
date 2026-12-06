// Stage 4 — Approve automation.
// On "Approve", auto-import the product (title, images, description, supplier
// link) as a DRAFT product into the store — via Shopify Admin API, or the
// AutoDS / DSers webhook — so it is ready to publish with zero copy-paste.

import type { ImportRecord, ScoredCandidate } from "./types";
import { config } from "./env";

export function buildDraftProduct(c: ScoredCandidate): Record<string, unknown> {
  const top = c.suppliers[0];
  // Keystone markup is computed on the USD-normalized cost — a ¥720 quote must
  // not become "$1,800 retail". Unconvertible costs fall back to the $10 base.
  const costUsd =
    top && typeof top.price_usd === "number" && top.price_usd > 0
      ? top.price_usd
      : top && String(top.currency ?? "USD").toUpperCase() === "USD" && top.price > 0
        ? top.price
        : null;
  const price = costUsd ?? 10;
  // Simple keystone markup for suggested retail (cost × 2.5, charm pricing).
  const suggestedRetail = Math.max(9.99, Math.round(price * 2.5 * 100) / 100 - 0.01);
  const views = c.engagement_metrics.views ?? 0;
  const sold = c.engagement_metrics.sold_count ?? 0;
  const description =
    `${c.product_name} — trending now with ${views.toLocaleString()} views across ` +
    `${c.platforms.join(", ")}${sold ? ` and ${sold.toLocaleString()}+ units sold` : ""}. ` +
    `${top ? `Fulfilled by ${top.supplier_name} (${top.supplier_domain}), ships in ${top.shipping_time}, MOQ ${top.moq}. ` : ""}` +
    `Discovered & validated by TrendScout.`;
  return {
    title: c.product_name,
    description,
    images: [c.thumbnail_image_url, ...(top?.image_url ? [top.image_url] : [])],
    supplier_url: top?.supplier_url ?? "",
    supplier_name: top?.supplier_name ?? "",
    cost: top?.price ?? 10, // raw supplier quote (see currency)
    cost_usd: costUsd, // USD-normalized cost (null = unconvertible)
    price: suggestedRetail,
    currency: top?.currency ?? "USD",
    moq: top?.moq ?? 1,
    shipping_time: top?.shipping_time ?? "",
    tags: ["trendscout", ...c.platforms.map((p) => p.toLowerCase().replace(/\s+/g, "-")), ...(c.keyword ? [c.keyword] : [])],
    status: "draft",
    proof_of_demand: c.content_links,
    trendscout_score: c.scores.total,
  };
}

async function postJson(url: string, body: unknown, headers: Record<string, string> = {}): Promise<{ ok: boolean; id: string; detail: string }> {
  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...headers },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(25_000),
    });
    const text = await res.text();
    let id = "";
    try {
      const parsed = JSON.parse(text) as Record<string, unknown>;
      const p = (parsed.product ?? parsed) as Record<string, unknown>;
      id = String(p.id ?? p.product_id ?? p.orderId ?? "");
    } catch {
      /* non-JSON response */
    }
    return { ok: res.ok, id, detail: `${res.status} ${text.slice(0, 200)}` };
  } catch (err) {
    return { ok: false, id: "", detail: err instanceof Error ? err.message : String(err) };
  }
}

/**
 * Import an approved candidate as a draft product.
 * Provider auto-selection: Shopify Admin API > AutoDS webhook > DSers webhook.
 * With no provider configured, returns a simulated import record (demo mode).
 */
export async function importCandidate(c: ScoredCandidate): Promise<ImportRecord> {
  const payload = buildDraftProduct(c);
  const now = new Date().toISOString();

  if (config.shopify.store && config.shopify.token) {
    const body = {
      product: {
        title: payload.title,
        body_html: payload.description,
        vendor: String(payload.supplier_name) || "TrendScout",
        product_type: String((payload.tags as string[] | undefined)?.[2] ?? "Trending"),
        tags: (payload.tags as string[]).join(", "),
        images: (payload.images as string[]).map((src) => ({ src })),
        status: "draft",
      },
    };
    const res = await postJson(
      `https://${config.shopify.store}/admin/api/2024-10/products.json`,
      body,
      { "X-Shopify-Access-Token": config.shopify.token },
    );
    return {
      provider: res.ok ? "Shopify" : `Shopify (failed: ${res.detail})`,
      external_id: res.id || "draft",
      url: res.ok && res.id ? `https://${config.shopify.store}/admin/products/${res.id}` : undefined,
      demo: !res.ok,
      payload: res.ok ? payload : { ...payload, _error: res.detail },
      imported_at: now,
    };
  }

  for (const [provider, webhook] of [
    ["AutoDS", config.autodsWebhook],
    ["DSers", config.dsersWebhook],
  ] as const) {
    if (!webhook) continue;
    const res = await postJson(webhook, { action: "import_draft_product", ...payload });
    return {
      provider: res.ok ? provider : `${provider} (failed: ${res.detail})`,
      external_id: res.id || "queued",
      demo: !res.ok,
      payload: res.ok ? payload : { ...payload, _error: res.detail },
      imported_at: now,
    };
  }

  // Demo mode: simulated import with full payload preview.
  return {
    provider: "Demo (Shopify draft simulated)",
    external_id: `draft_${Math.random().toString(36).slice(2, 8)}`,
    url: undefined,
    demo: true,
    payload,
    imported_at: now,
  };
}
