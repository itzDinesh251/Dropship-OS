// Storage layer: a JSON-file store mirroring the Airtable/Sheets table names
// from the spec ("Raw_Trend_Feed", "Scored_Candidates"). Production can mirror
// every write to Airtable via src/lib/airtable.ts.

import { promises as fs } from "fs";
import path from "path";
import { randomUUID } from "crypto";
import type {
  DigestRecord,
  PipelineRun,
  RawTrendItem,
  ScoredCandidate,
  TrendSignal,
} from "./types";

const DATA_DIR =
  process.env.DATA_DIR ||
  (process.env.VERCEL ? "/tmp/trendscout-data" : path.join(process.cwd(), "data"));
const DB_PATH = path.join(DATA_DIR, "trendscout.json");

export interface Db {
  meta: { version: number; created_at: string };
  runs: PipelineRun[];
  raw_trend_feed: RawTrendItem[];
  scored_candidates: ScoredCandidate[];
  trend_signals: TrendSignal[];
  digests: DigestRecord[];
}

const g = globalThis as unknown as {
  __trendscoutDb?: Db;
  __trendscoutLoading?: Promise<Db>;
};

function emptyDb(): Db {
  return {
    meta: { version: 1, created_at: new Date().toISOString() },
    runs: [],
    raw_trend_feed: [],
    scored_candidates: [],
    trend_signals: [],
    digests: [],
  };
}

export async function getDb(): Promise<Db> {
  if (g.__trendscoutDb) return g.__trendscoutDb;
  if (!g.__trendscoutLoading) {
    g.__trendscoutLoading = (async () => {
      await fs.mkdir(DATA_DIR, { recursive: true });
      try {
        const raw = await fs.readFile(DB_PATH, "utf8");
        g.__trendscoutDb = JSON.parse(raw) as Db;
      } catch {
        g.__trendscoutDb = emptyDb();
        await persist();
      }
      return g.__trendscoutDb!;
    })();
  }
  return g.__trendscoutLoading;
}

// Serialized write queue: parallel pipeline stages may persist concurrently;
// a shared tmp path would race (rename ENOENT) and drop writes.
let writeChain: Promise<void> = Promise.resolve();

async function persist(): Promise<void> {
  if (!g.__trendscoutDb) return;
  writeChain = writeChain
    .then(async () => {
      const db = g.__trendscoutDb;
      if (!db) return;
      await fs.mkdir(DATA_DIR, { recursive: true });
      const tmp = `${DB_PATH}.${randomUUID().slice(0, 8)}.tmp`;
      await fs.writeFile(tmp, JSON.stringify(db, null, 2), "utf8");
      await fs.rename(tmp, DB_PATH);
    })
    .catch((err) => {
      console.warn("[store] persist failed:", err);
    });
  return writeChain;
}

export function newId(prefix: string): string {
  return `${prefix}_${randomUUID().slice(0, 8)}`;
}

/** Append (or refresh by id) rows in Raw_Trend_Feed. */
export async function appendRawItems(items: RawTrendItem[]): Promise<number> {
  const db = await getDb();
  let added = 0;
  for (const item of items) {
    const idx = db.raw_trend_feed.findIndex((r) => r.id === item.id);
    if (idx >= 0) {
      // Keep first-seen/baseline/image_hash, refresh metrics + scrape date.
      db.raw_trend_feed[idx] = {
        ...db.raw_trend_feed[idx],
        ...item,
        date_first_seen: db.raw_trend_feed[idx].date_first_seen,
        baseline_engagement_score: db.raw_trend_feed[idx].baseline_engagement_score,
        image_hash: item.image_hash ?? db.raw_trend_feed[idx].image_hash,
      };
    } else {
      db.raw_trend_feed.push(item);
      added++;
    }
  }
  await persist();
  return added;
}

/** Upsert rows in Scored_Candidates, preserving review status & imports. */
export async function upsertCandidates(cands: ScoredCandidate[]): Promise<void> {
  const db = await getDb();
  for (const cand of cands) {
    const idx = db.scored_candidates.findIndex((c) => c.id === cand.id);
    if (idx >= 0) {
      const prev = db.scored_candidates[idx];
      db.scored_candidates[idx] = {
        ...cand,
        status: prev.status,
        import: prev.import,
      };
    } else {
      db.scored_candidates.push(cand);
    }
  }
  await persist();
}

export async function updateCandidate(
  id: string,
  patch: Partial<ScoredCandidate>,
): Promise<ScoredCandidate | null> {
  const db = await getDb();
  const idx = db.scored_candidates.findIndex((c) => c.id === id);
  if (idx < 0) return null;
  db.scored_candidates[idx] = { ...db.scored_candidates[idx], ...patch };
  await persist();
  return db.scored_candidates[idx];
}

function idOverlap(a: string[], b: string[]): number {
  if (!a.length || !b.length) return 0;
  const sa = new Set(a);
  const sb = new Set(b);
  let inter = 0;
  for (const x of sb) if (sa.has(x)) inter++;
  return inter / (sa.size + sb.size - inter);
}

/**
 * Reconcile Scored_Candidates with the latest scored set (spec: "keep only
 * items scoring above threshold"). Pending rows that dropped out are removed;
 * reviewed rows (approved/rejected) are kept as history.
 *
 * Cluster-composition changes rename canonical ids (a longer-named row joining
 * a cluster changes its slug) — each new candidate first adopts the id of the
 * best-overlapping existing row (≥0.5 of merged_item_ids), so review status
 * and import records survive. upsertCandidates then preserves status/import
 * for matching ids.
 */
export async function reconcileCandidates(scored: ScoredCandidate[]): Promise<{ kept: number; dropped: number }> {
  const db = await getDb();
  const existing = [...db.scored_candidates];
  const used = new Set<string>();

  const adopted = scored.map((c) => {
    if (existing.some((e) => e.id === c.id) && !used.has(c.id)) {
      used.add(c.id);
      return c;
    }
    let best: ScoredCandidate | null = null;
    let bestScore = 0;
    for (const e of existing) {
      if (used.has(e.id)) continue;
      const overlap = idOverlap(e.merged_item_ids, c.merged_item_ids);
      // Prefer adopting a reviewed row when overlaps tie.
      const score = overlap + (e.status !== "pending" ? 0.01 : 0);
      if (overlap >= 0.5 && score > bestScore) {
        best = e;
        bestScore = score;
      }
    }
    if (!best) return c;
    used.add(best.id);
    return {
      ...c,
      id: best.id,
      first_seen: new Date(
        Math.min(new Date(best.first_seen).getTime(), new Date(c.first_seen).getTime()),
      ).toISOString(),
    };
  });

  const keptIds = new Set(adopted.map((c) => c.id));
  let dropped = 0;
  db.scored_candidates = db.scored_candidates.filter((c) => {
    if (keptIds.has(c.id) || c.status !== "pending") return true;
    dropped++;
    return false;
  });
  await upsertCandidates(adopted);
  return { kept: adopted.length, dropped };
}

/** Drop raw feed rows older than maxAgeDays (bounds storage + Stage 2 scan cost). */
export async function pruneRawFeed(maxAgeDays: number): Promise<number> {
  const db = await getDb();
  const cutoff = Date.now() - maxAgeDays * 86_400_000;
  const before = db.raw_trend_feed.length;
  db.raw_trend_feed = db.raw_trend_feed.filter(
    (r) => new Date(r.date_scraped).getTime() >= cutoff,
  );
  const removed = before - db.raw_trend_feed.length;
  if (removed > 0) await persist();
  return removed;
}

export async function addRun(run: PipelineRun): Promise<void> {
  const db = await getDb();
  db.runs.push(run);
  db.runs = db.runs.slice(-50);
  await persist();
}

export async function addDigest(d: DigestRecord): Promise<void> {
  const db = await getDb();
  db.digests.push(d);
  db.digests = db.digests.slice(-30);
  await persist();
}

export async function getTrendSignals(): Promise<TrendSignal[]> {
  const db = await getDb();
  return db.trend_signals;
}

export async function setTrendSignals(sigs: TrendSignal[]): Promise<void> {
  const db = await getDb();
  db.trend_signals = sigs;
  await persist();
}
