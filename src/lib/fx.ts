// src/lib/fx.ts — free, keyless FX rates for cross-currency supplier ranking.
//
// The spec ranking formula (rating × sold_count / price) is only meaningful
// when prices are comparable. Suppliers quote in USD (AliExpress, CJ, Spocket,
// Zendrop), CNY (1688), and mixed currencies (Alibaba) — so we normalize every
// price to USD before ranking. Rates come from free no-key sources:
//   1. https://open.er-api.com/v6/latest/USD  (160+ currencies, daily)
//   2. https://api.frankfurter.app/latest?from=USD  (ECB reference rates)
// Policy (honest, never fabricates):
//   - USD prices pass through unchanged even with no rates available.
//   - A non-USD price with no usable rate converts to null → ranks LAST,
//     exactly like an unpriced listing. We never compare raw numbers
//     across currencies and never guess an FX rate.
//   - Rates are cached 24h in-process; a failed refresh reuses the last
//     good snapshot; repeated failures are negative-cached 15 min so a
//     blocked network cannot stall every pipeline run.

export type FxRates = Record<string, number>; // ISO code -> units per 1 USD

const SUCCESS_TTL_MS = 24 * 60 * 60 * 1000; // daily pipeline → 24h is plenty
const FAILURE_TTL_MS = 15 * 60 * 1000;

const SOURCES = [
  "https://open.er-api.com/v6/latest/USD",
  "https://api.frankfurter.app/latest?from=USD",
];

interface FxCache {
  at: number;
  rates: FxRates | null;
  ok: boolean;
}

function cacheSlot(): { fx?: FxCache } {
  return globalThis as unknown as { fx?: FxCache };
}

/** Pure conversion. Returns the USD-equivalent price, or null when the
 *  conversion is unknown (non-USD with no rate, or a non-positive price). */
export function usdPrice(
  price: number,
  currency: string | undefined | null,
  rates: FxRates | null,
): number | null {
  if (!Number.isFinite(price) || price <= 0) return null;
  const cur = (currency || "USD").toUpperCase();
  if (cur === "USD") return price; // USD is the base — no rate needed
  if (!rates) return null;
  const r = rates[cur];
  if (!Number.isFinite(r) || r <= 0) return null;
  return price / r;
}

/** Fetch USD-based rates (cached). Returns null when no source is reachable
 *  and no earlier snapshot exists — callers must treat that as "unknown". */
export async function getUsdRates(): Promise<FxRates | null> {
  const slot = cacheSlot();
  const now = Date.now();
  const hit = slot.fx;
  if (hit && now - hit.at < (hit.ok ? SUCCESS_TTL_MS : FAILURE_TTL_MS)) {
    return hit.rates;
  }

  let rates: FxRates | null = null;
  for (const url of SOURCES) {
    try {
      const res = await fetch(url, { signal: AbortSignal.timeout(8000) });
      if (!res.ok) continue;
      const data = (await res.json()) as { rates?: FxRates };
      if (data.rates && typeof data.rates === "object" && Object.keys(data.rates).length > 0) {
        rates = data.rates;
        break;
      }
    } catch {
      // try the next source
    }
  }

  if (rates) {
    slot.fx = { at: now, rates, ok: true };
    return rates;
  }
  // Failure: negative-cache so one blocked network doesn't retry every call,
  // but keep serving a stale snapshot if we ever had one.
  slot.fx = { at: now, rates: hit?.rates ?? null, ok: false };
  return hit?.rates ?? null;
}

// ── test hooks (deterministic rates, no network) ────────────────────────────
export function setFxRatesForTests(rates: FxRates | null): void {
  cacheSlot().fx = { at: Date.now(), rates, ok: rates !== null };
}

export function resetFxRates(): void {
  delete cacheSlot().fx;
}
