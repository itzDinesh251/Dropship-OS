// Shared Apify REST helper — the spec's scraping layer ("Apify HTTP API calls").

import { config } from "../env";

export async function runApifyActor(
  actor: string,
  input: Record<string, unknown>,
  timeoutMs = 90_000,
): Promise<Record<string, unknown>[]> {
  const url = `https://api.apify.com/v2/acts/${actor}/run-sync-get-dataset-items?token=${config.apify.token}`;
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
    signal: AbortSignal.timeout(timeoutMs),
  });
  if (!res.ok) throw new Error(`Apify ${actor}: ${res.status} ${await res.text()}`);
  return (await res.json()) as Record<string, unknown>[];
}

export function asNum(v: unknown, fallback = 0): number {
  const n = Number(v);
  return Number.isFinite(n) ? n : fallback;
}

export function asStr(v: unknown, fallback = ""): string {
  return v == null ? fallback : String(v);
}

function fnv1a(s: string): string {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0).toString(36);
}

/**
 * Stable row id across runs. Actor rows without a native id fall back to the
 * content URL, then to a name+seller hash — never positional `row-${i}`, which
 * would re-append the same row as "new" on every run.
 */
export function stableId(prefix: string, r: Record<string, unknown>): string {
  const native = asStr(
    r.id ?? r.videoId ?? r.awemeId ?? r.adArchiveID ?? r.adId ?? r.asin ?? r.postId ?? r.pinId,
  ).replace(/[^a-zA-Z0-9._-]/g, "").slice(0, 64);
  if (native) return `${prefix}:${native}`;
  const url = asStr(r.contentUrl ?? r.url ?? r.link ?? r.videoUrl ?? r.postUrl ?? r.productUrl)
    .replace(/^https?:\/\//, "")
    .replace(/[#?].*$/, "")
    .slice(0, 96);
  if (url) return `${prefix}:${url}`;
  return `${prefix}:${fnv1a(asStr(r.productName ?? r.title ?? r.desc) + "|" + asStr(r.sellerName ?? r.authorName ?? r.pageName))}`;
}

/**
 * Parse unix seconds / unix millis / ISO-ish strings into a safe ISO timestamp.
 * Never throws; returns `fallback` when unparseable or out of range.
 */
export function safeIsoDate(v: unknown, fallback: string): string {
  if (v == null || v === "" || v === 0) return fallback;
  const s = String(v);
  let d: Date;
  if (/^\d{9,13}$/.test(s)) {
    const n = Number(s);
    d = new Date(s.length <= 10 ? n * 1000 : n);
  } else {
    d = new Date(s);
  }
  const t = d.getTime();
  if (!Number.isFinite(t) || Math.abs(t - Date.now()) > 20 * 365 * 86_400_000) return fallback;
  return d.toISOString();
}
