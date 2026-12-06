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
