// Pipeline orchestrator — runs Stages 1→3 end to end and records a run log.
//   Stage 1  Discovery      → append to Raw_Trend_Feed (+ Airtable mirror)
//   Stage 2  Dedup + Score  → upsert Scored_Candidates
//   Stage 3  Auto-sourcing  → reverse image search, top-3 suppliers per row

import { randomUUID } from "crypto";
import type { PipelineRun, RunLog, SourceKey, ScoredCandidate, TrendSignal } from "./types";
import { config, pipelineMode } from "./env";
import { SOURCES, discover } from "./sources";
import { bumpDemoRunIndex } from "./demo/seed";
import { mergeRawItems } from "./dedupe";
import { perceptualHash } from "./imagehash";
import { scoreProducts } from "./scoring";
import { findSuppliers } from "./sourcing";
import {
  getDb,
  appendRawItems,
  upsertCandidates,
  reconcileCandidates,
  pruneRawFeed,
  addRun,
  newId,
  getTrendSignals,
  setTrendSignals,
} from "./store";
import { mirrorRawItems, mirrorCandidates } from "./airtable";
import { mirrorSheetsRawItems, mirrorSheetsCandidates } from "./sheets";

export interface RunOptions {
  /** Restrict discovery to these sources (default: scheduled set). */
  sources?: SourceKey[];
  trigger?: string;
  /** Build + send the daily digest after the run (Stage 5). */
  digest?: boolean;
}

function timed(logs: RunLog[], stage: string, detail: string, fn: () => Promise<number | string | void>) {
  return (async () => {
    const t0 = Date.now();
    try {
      const result = await fn();
      logs.push({
        stage,
        detail: typeof result === "string" ? `${detail} — ${result}` : detail,
        count: typeof result === "number" ? result : undefined,
        ms: Date.now() - t0,
        ok: true,
      });
    } catch (err) {
      logs.push({
        stage,
        detail,
        ms: Date.now() - t0,
        ok: false,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  })();
}

export async function runPipeline(opts: RunOptions = {}): Promise<PipelineRun> {
  const started = new Date();
  const runId = newId("run");
  const mode = pipelineMode();
  const logs: RunLog[] = [];
  const runIdx = bumpDemoRunIndex();

  const requested = opts.sources ?? SOURCES.map((s) => s.key);
  const sources = SOURCES.filter((s) => requested.includes(s.key));

  const run: PipelineRun = {
    id: runId,
    trigger: opts.trigger ?? "manual",
    started_at: started.toISOString(),
    mode,
    sources: sources.map((s) => s.key),
    logs,
    stats: { raw_added: 0, candidates_total: 0, suppliers_found: 0 },
  };

  // ── Stage 1 · Discovery (sources run in parallel — one slow scraper
  //    must not eat the whole function budget) ──────────────────────────────
  let rawAdded = 0;
  const collectedSignals: TrendSignal[] = [];
  await Promise.all(
    sources.map((src) =>
      timed(logs, "Stage 1 · Discovery", `${src.label} (${src.tool})`, async () => {
        const res = await discover(src.key, runId);
        // Compute perceptual hashes at ingest and persist them on the row —
        // Stage 2 then reuses stored hashes instead of re-fetching thumbnails.
        for (const item of res.items) {
          if (!item.image_hash && item.thumbnail_image_url) {
            item.image_hash = (await perceptualHash(item.thumbnail_image_url)) ?? undefined;
          }
        }
        const added = await appendRawItems(res.items);
        rawAdded += added;
        collectedSignals.push(...res.signals);
        await Promise.all([mirrorRawItems(res.items), mirrorSheetsRawItems(res.items)]);
        if (res.error) {
          logs.push({
            stage: "Stage 1 · Discovery",
            detail: `${src.label} failed — ${res.mode === "demo" ? "fell back to demo feed" : "skipped (live feed stays clean)"}`,
            ms: 0,
            ok: false,
            error: res.error,
          });
        }
        return res.items.length;
      }),
    ),
  );
  run.stats.raw_added = rawAdded;

  // Retention: bound the feed so Stage 2 dedup + storage stay fast over time.
  await timed(logs, "Stage 1 · Discovery", `Retention prune (>${config.rawRetentionDays} days)`, async () => {
    return pruneRawFeed(config.rawRetentionDays);
  });

  // Persist momentum signals (Google Trends / Amazon / Pinterest) for scoring.
  if (collectedSignals.length > 0) {
    const merged = new Map<string, TrendSignal>();
    for (const s of (await getTrendSignals()).concat(collectedSignals)) {
      merged.set(s.keyword.toLowerCase(), s);
    }
    await setTrendSignals([...merged.values()]);
    logs.push({
      stage: "Stage 1 · Discovery",
      detail: "Trend momentum signals refreshed",
      count: collectedSignals.length,
      ms: 0,
      ok: true,
    });
  }

  // ── Stage 2 · Dedup & Scoring ────────────────────────────────────────────
  await timed(logs, "Stage 2 · Dedup & Scoring", "Perceptual-hash + fuzzy-name clustering, weighted scoring", async () => {
    const db = await getDb();
    const merged = await mergeRawItems(db.raw_trend_feed);
    const candidates = scoreProducts(merged, db.trend_signals);
    // Spec: "keep only items scoring above threshold" — pending rows that
    // dropped out are removed; reviewed rows survive as history.
    const { kept, dropped, weekRetained } = await reconcileCandidates(candidates);
    run.stats.candidates_total = kept;
    return `${kept} kept, ${dropped} dropped${weekRetained ? `, ${weekRetained} carried over from earlier this week` : ""}`;
  });

  // ── Stage 3 · Auto-sourcing ──────────────────────────────────────────────
  await timed(logs, "Stage 3 · Auto-sourcing", "Reverse image search → top-3 wholesale suppliers", async () => {
    const db = await getDb();
    // Enrich every pending candidate that has no suppliers yet. (Week-queue
    // rows live at most one ISO week, so supplier data can't go stale before a
    // row leaves the queue — the old refresh-if-stale clause is gone, and
    // sourcing must NOT touch date_scored: that clock drives the weekly queue.)
    const targets = db.scored_candidates.filter((c) => c.status === "pending" && c.suppliers.length === 0);
    let found = 0;
    const updates: ScoredCandidate[] = [];
    for (const c of targets) {
      const suppliers = await findSuppliers(c.canonical_key, c.keyword ?? c.product_name, c.thumbnail_image_url, runIdx);
      found += suppliers.length;
      updates.push({ ...c, suppliers });
    }
    if (updates.length) await upsertCandidates(updates);
    run.stats.suppliers_found = found;
    return updates.length;
  });

  // Data mirrors of the scored table (Airtable + Google Sheets)
  await timed(logs, "Storage", "Mirror Scored_Candidates → Airtable / Google Sheets", async () => {
    const db = await getDb();
    await Promise.all([mirrorCandidates(db.scored_candidates), mirrorSheetsCandidates(db.scored_candidates)]);
    return db.scored_candidates.length;
  });

  run.finished_at = new Date().toISOString();
  await addRun(run);
  return run;
}
