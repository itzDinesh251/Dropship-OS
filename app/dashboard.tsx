"use client";

// Stage 4 — Review dashboard (human-in-the-loop).
// ✅ Product + thumbnail  ▶️ proof-of-demand links  📈 scores & platforms
// 🛒 top-3 suppliers with price/MOQ  ⬜ Approve / ❌ Reject → auto-import.

import { useCallback, useEffect, useMemo, useState } from "react";
import type {
  CandidateStatus,
  DigestRecord,
  IntegrationStatus,
  PipelineRun,
  Platform,
  ScoredCandidate,
  SupplierMatch,
} from "@/lib/types";

interface StateResponse {
  now: string;
  mode: "demo" | "live";
  integrations: IntegrationStatus[];
  config: { scoreThreshold: number; topNPerWeek: number; dashboardUrl: string };
  sources: { key: string; label: string; platform: string; frequency: string; tool: string }[];
  stats: {
    raw_items: number;
    candidates: number;
    pending: number;
    approved: number;
    rejected: number;
    avg_score: number;
  };
  candidates: ScoredCandidate[];
  runs: PipelineRun[];
  digests: DigestRecord[];
}

const PLATFORM_STYLE: Record<string, string> = {
  TikTok: "bg-cyan-500/15 text-cyan-300 border-cyan-500/20",
  IG: "bg-pink-500/15 text-pink-300 border-pink-500/20",
  "FB Ads": "bg-blue-500/15 text-blue-300 border-blue-500/20",
  Pinterest: "bg-red-500/15 text-red-300 border-red-500/20",
  Reddit: "bg-orange-500/15 text-orange-300 border-orange-500/20",
  Amazon: "bg-amber-500/15 text-amber-300 border-amber-500/20",
  "Google Trends": "bg-teal-500/15 text-teal-300 border-teal-500/20",
};

function PlatformBadge({ platform }: { platform: Platform | string }) {
  return (
    <span className={`chip border ${PLATFORM_STYLE[platform] ?? "bg-slate-500/15 text-slate-300 border-slate-500/20"}`}>
      {platform}
    </span>
  );
}

function fmt(n: number | undefined): string {
  if (n == null) return "—";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(Math.round(n));
}

function ScoreBar({ score }: { score: number }) {
  const pct = Math.round(score * 100);
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 w-full max-w-[140px] overflow-hidden rounded-full bg-white/[0.07]">
        <div
          className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-lime-300"
          style={{ width: `${Math.max(4, pct)}%` }}
        />
      </div>
      <span className="text-sm font-bold tabular-nums text-emerald-300">{pct}</span>
    </div>
  );
}

function StatCard({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="card px-4 py-3">
      <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">{label}</div>
      <div className="mt-1 text-2xl font-bold text-slate-100">{value}</div>
      {sub && <div className="mt-0.5 text-xs text-slate-500">{sub}</div>}
    </div>
  );
}

function SupplierRow({ s, rank }: { s: SupplierMatch; rank: number }) {
  return (
    <div className="flex items-center justify-between gap-2 rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2">
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <span className="chip bg-amber-500/15 text-amber-300">#{rank + 1}</span>
          <span className="truncate text-sm font-medium text-slate-200">{s.supplier_name}</span>
        </div>
        <div className="mt-0.5 flex flex-wrap items-center gap-x-2 text-[11px] text-slate-400">
          <span>{s.supplier_domain}</span>
          <span>MOQ {s.moq}</span>
          <span>🚢 {s.shipping_time}</span>
          <span>⭐ {s.rating.toFixed(1)}</span>
          <span>{fmt(s.sold_count)} sold</span>
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <div className="text-right">
          <div className="text-sm font-bold text-emerald-300">
            ${(s.price_usd ?? s.price).toFixed(2)}
            {(s.currency ?? "USD").toUpperCase() !== "USD" && (
              <span className="ml-1 text-[10px] font-normal text-white/50">
                {s.price.toFixed(2)} {s.currency}
                {s.price_usd == null ? " · unconverted" : ""}
              </span>
            )}
          </div>
          <div className="text-[10px] text-slate-500">unit cost</div>
        </div>
        <a className="btn-ghost !py-1 !px-2 !text-xs" href={s.supplier_url} target="_blank" rel="noreferrer">
          Buy / Import ↗
        </a>
      </div>
    </div>
  );
}

function CandidateCard({
  c,
  onAction,
  busy,
}: {
  c: ScoredCandidate;
  onAction: (id: string, action: "approve" | "reject" | "reset") => void;
  busy: boolean;
}) {
  const [showPayload, setShowPayload] = useState(false);
  const statusChip: Record<CandidateStatus, React.ReactNode> = {
    pending: <span className="chip border border-slate-500/25 bg-slate-500/10 text-slate-300">⬜ Pending review</span>,
    approved: <span className="chip border border-emerald-500/25 bg-emerald-500/10 text-emerald-300">✅ Approved</span>,
    rejected: <span className="chip border border-rose-500/25 bg-rose-500/10 text-rose-300">❌ Rejected</span>,
  };

  return (
    <div className="card flex flex-col overflow-hidden transition-transform duration-200 hover:-translate-y-0.5">
      <div className="relative h-44 w-full overflow-hidden bg-slate-950">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={c.thumbnail_image_url}
          alt={c.product_name}
          className="h-full w-full object-cover"
          loading="lazy"
        />
        <div className="absolute left-3 top-3 flex flex-wrap gap-1.5">
          {c.platforms.map((p) => (
            <PlatformBadge key={p} platform={p} />
          ))}
        </div>
        <div className="absolute right-3 top-3">{statusChip[c.status]}</div>
        <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-slate-950/90 to-transparent px-3 pb-2 pt-8">
          <h3 className="text-base font-bold leading-tight text-white drop-shadow">{c.product_name}</h3>
        </div>
      </div>

      <div className="flex flex-1 flex-col gap-3 p-4">
        <div>
          <div className="mb-1 flex items-center justify-between text-[11px] text-slate-400">
            <span className="font-semibold uppercase tracking-wider">Trend score</span>
            <span>
              growth {(c.scores.engagement_growth_rate * 100).toFixed(0)} · cross {(c.scores.cross_platform_mentions * 100).toFixed(0)} · trends {(c.scores.google_trends_momentum * 100).toFixed(0)}
            </span>
          </div>
          <ScoreBar score={c.scores.total} />
        </div>

        <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs text-slate-300">
          <div>
            👀 <b>{fmt(c.engagement_metrics.views)}</b> views
          </div>
          <div>
            ❤️ <b>{fmt(c.engagement_metrics.likes)}</b> likes
          </div>
          <div>
            💬 <b>{fmt(c.engagement_metrics.comments)}</b> comments
          </div>
          <div>
            🛒 <b>{fmt(c.engagement_metrics.sold_count)}</b> sold
          </div>
        </div>

        <div>
          <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            ▶️ Proof of demand
          </div>
          <div className="flex flex-wrap gap-1.5">
            {c.content_links.slice(0, 4).map((l) => (
              <a
                key={l.url}
                href={l.url}
                target="_blank"
                rel="noreferrer"
                className="chip border border-white/10 bg-white/[0.03] text-slate-300 hover:bg-white/[0.08]"
                title={l.url}
              >
                {l.platform} ↗
              </a>
            ))}
          </div>
        </div>

        <div>
          <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            🛒 Top suppliers (wholesale only)
          </div>
          <div className="flex flex-col gap-1.5">
            {c.suppliers.length === 0 && (
              <div className="rounded-lg border border-dashed border-white/10 px-3 py-2 text-xs text-slate-500">
                Reverse image search pending — run the pipeline to auto-source.
              </div>
            )}
            {c.suppliers.map((s, i) => (
              <SupplierRow key={s.supplier_url} s={s} rank={i} />
            ))}
          </div>
        </div>

        {c.import && (
          <div className="rounded-lg border border-emerald-500/25 bg-emerald-500/[0.07] px-3 py-2 text-xs text-emerald-200">
            Imported to <b>{c.import.provider}</b> as draft <b>{c.import.external_id}</b>
            {c.import.demo && " (demo — connect Shopify/AutoDS/DSers for real imports)"}{" "}
            <button className="underline decoration-dotted" onClick={() => setShowPayload((v) => !v)}>
              {showPayload ? "hide payload" : "view payload"}
            </button>
            {showPayload && (
              <pre className="mt-2 max-h-48 overflow-auto rounded bg-slate-950/70 p-2 text-[10px] text-slate-300">
                {JSON.stringify(c.import.payload, null, 2)}
              </pre>
            )}
          </div>
        )}

        <div className="mt-auto flex gap-2 pt-1">
          {c.status !== "approved" ? (
            <button className="btn-primary flex-1" disabled={busy} onClick={() => onAction(c.id, "approve")}>
              ⬜ Approve
            </button>
          ) : (
            <button className="btn-ghost flex-1" disabled={busy} onClick={() => onAction(c.id, "reset")}>
              ↩︎ Move back to pending
            </button>
          )}
          {c.status !== "rejected" && (
            <button className="btn-danger" disabled={busy} onClick={() => onAction(c.id, "reject")}>
              ❌ Reject
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

export default function Dashboard() {
  const [data, setData] = useState<StateResponse | null>(null);
  const [tab, setTab] = useState<"all" | CandidateStatus>("all");
  const [query, setQuery] = useState("");
  const [running, setRunning] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [digestBusy, setDigestBusy] = useState(false);

  const refresh = useCallback(async () => {
    const res = await fetch("/api/state", { cache: "no-store" });
    setData((await res.json()) as StateResponse);
  }, []);

  useEffect(() => {
    refresh();
    // Deep-links from the digest (?q=sunset+lamp) pre-fill the search box.
    const q = new URLSearchParams(window.location.search).get("q");
    if (q) setQuery(q);
  }, [refresh]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(t);
  }, [toast]);

  const runScan = async () => {
    setRunning(true);
    try {
      const res = await fetch("/api/scan", { method: "POST" });
      const run = (await res.json()) as PipelineRun;
      setToast(`Pipeline finished — ${run.stats.raw_added} new items, ${run.stats.candidates_total} candidates scored.`);
      await refresh();
    } catch {
      setToast("Pipeline run failed — check server logs.");
    } finally {
      setRunning(false);
    }
  };

  const onAction = async (id: string, action: "approve" | "reject" | "reset") => {
    setBusyId(id);
    try {
      const res = await fetch(`/api/candidates/${encodeURIComponent(id)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action }),
      });
      const updated = (await res.json()) as ScoredCandidate;
      if (action === "approve") {
        setToast(
          `✅ Approved & imported to ${updated.import?.provider ?? "store"} (draft ${updated.import?.external_id ?? ""})`,
        );
      } else if (action === "reject") {
        setToast("❌ Candidate rejected.");
      }
      await refresh();
    } finally {
      setBusyId(null);
    }
  };

  const sendDigestNow = async () => {
    setDigestBusy(true);
    try {
      const res = await fetch("/api/digest/send", { method: "POST" });
      const d = (await res.json()) as DigestRecord;
      setToast(`📨 Digest sent via ${d.channels.map((c) => c.name).join(", ")}`);
      await refresh();
    } finally {
      setDigestBusy(false);
    }
  };

  const filtered = useMemo(() => {
    if (!data) return [];
    const q = query.trim().toLowerCase();
    return data.candidates.filter((c) => {
      if (tab !== "all" && c.status !== tab) return false;
      if (!q) return true;
      return (
        c.product_name.toLowerCase().includes(q) ||
        (c.keyword ?? "").toLowerCase().includes(q) ||
        c.platforms.some((p) => p.toLowerCase().includes(q))
      );
    });
  }, [data, tab, query]);

  if (!data) {
    return (
      <main className="mx-auto flex min-h-screen max-w-7xl items-center justify-center px-6">
        <div className="text-slate-400">Loading TrendScout…</div>
      </main>
    );
  }

  const lastRun = data.runs[0];

  return (
    <main className="mx-auto max-w-7xl px-4 pb-16 pt-6 sm:px-6">
      {/* ── Header ─────────────────────────────────────────────── */}
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-400 to-cyan-400 text-xl font-black text-slate-950">
            TS
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-white">
              TrendScout <span className="text-slate-500">· product research autopilot</span>
            </h1>
            <p className="text-xs text-slate-400">
              Discover → dedupe & score → auto-source → review → import to store
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <span
            className={`chip border px-2.5 py-1 ${
              data.mode === "live"
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : "border-amber-500/30 bg-amber-500/10 text-amber-300"
            }`}
          >
            {data.mode === "live" ? "● LIVE scraping" : "● DEMO data"}
          </span>
          <button className="btn-ghost" onClick={sendDigestNow} disabled={digestBusy}>
            📨 {digestBusy ? "Sending…" : "Send digest"}
          </button>
          <button className="btn-primary" onClick={runScan} disabled={running}>
            {running ? "⏳ Running pipeline…" : "▶ Run pipeline"}
          </button>
        </div>
      </header>

      {/* ── Stats ──────────────────────────────────────────────── */}
      <section className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <StatCard label="Raw trend feed" value={String(data.stats.raw_items)} sub="rows · Raw_Trend_Feed" />
        <StatCard label="Scored candidates" value={String(data.stats.candidates)} sub={`top ${data.config.topNPerWeek}/week`} />
        <StatCard label="Pending review" value={String(data.stats.pending)} sub="awaiting your click" />
        <StatCard label="Approved" value={String(data.stats.approved)} sub="imported as drafts" />
        <StatCard label="Rejected" value={String(data.stats.rejected)} />
        <StatCard
          label="Avg score"
          value={`${Math.round(data.stats.avg_score * 100)}`}
          sub={`threshold ${Math.round(data.config.scoreThreshold * 100)}`}
        />
      </section>

      {/* ── Pipeline activity ──────────────────────────────────── */}
      <section className="mt-6 grid gap-4 lg:grid-cols-3">
        <div className="card p-4 lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-300">⚙️ Pipeline activity</h2>
            {lastRun && (
              <span className="text-xs text-slate-500">
                last run · {new Date(lastRun.started_at).toLocaleString()} · trigger: {lastRun.trigger}
              </span>
            )}
          </div>
          {lastRun ? (
            <table className="mt-3 w-full text-left text-xs">
              <thead>
                <tr className="text-slate-500">
                  <th className="pb-2 font-medium">Stage</th>
                  <th className="pb-2 font-medium">Detail</th>
                  <th className="pb-2 text-right font-medium">Rows</th>
                  <th className="pb-2 text-right font-medium">Time</th>
                </tr>
              </thead>
              <tbody>
                {lastRun.logs.map((l, i) => (
                  <tr key={i} className="border-t border-white/[0.05] text-slate-300">
                    <td className="py-1.5 pr-2">
                      <span className={l.ok ? "text-emerald-400" : "text-rose-400"}>{l.ok ? "✓" : "✗"}</span>{" "}
                      {l.stage}
                    </td>
                    <td className="py-1.5 pr-2 text-slate-400">
                      {l.detail}
                      {l.error && <span className="ml-1 text-rose-400/80">({l.error})</span>}
                    </td>
                    <td className="py-1.5 text-right tabular-nums">{l.count ?? "—"}</td>
                    <td className="py-1.5 text-right tabular-nums text-slate-500">{l.ms}ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="mt-3 text-xs text-slate-500">
              No runs yet — hit <b>Run pipeline</b> to execute Stages 1–3 (TikTok daily set + scoring + sourcing).
            </p>
          )}
        </div>

        <div className="card p-4">
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-300">⏰ Schedule & sources</h2>
          <ul className="mt-3 space-y-2 text-xs">
            {data.sources.map((s) => (
              <li key={s.key} className="flex items-start justify-between gap-2 rounded-lg border border-white/[0.05] bg-white/[0.02] px-3 py-2">
                <div>
                  <div className="font-medium text-slate-200">{s.label}</div>
                  <div className="text-slate-500">{s.tool}</div>
                </div>
                <span className={`chip border ${s.frequency === "daily" ? "border-cyan-500/25 bg-cyan-500/10 text-cyan-300" : "border-violet-500/25 bg-violet-500/10 text-violet-300"}`}>
                  {s.frequency}
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-[11px] leading-relaxed text-slate-500">
            Cron: daily 06:00 UTC (TikTok set + digest) · weekly Mon 07:00 UTC (full sweep). Stages 1–3 run every 24h;
            the digest lands daily with the top 5 candidates and links back here.
          </p>
        </div>
      </section>

      {/* ── Candidate review ───────────────────────────────────── */}
      <section className="mt-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-bold text-white">🧾 Candidate review</h2>
          <div className="flex flex-wrap items-center gap-2">
            {(["all", "pending", "approved", "rejected"] as const).map((t) => (
              <button
                key={t}
                onClick={() => setTab(t)}
                className={`chip border px-3 py-1.5 capitalize ${
                  tab === t
                    ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-200"
                    : "border-white/10 bg-white/[0.02] text-slate-400 hover:bg-white/[0.06]"
                }`}
              >
                {t}
                <span className="ml-1 text-[10px] opacity-70">
                  {t === "all" ? data.stats.candidates : t === "pending" ? data.stats.pending : t === "approved" ? data.stats.approved : data.stats.rejected}
                </span>
              </button>
            ))}
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search products, keywords…"
              className="w-56 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-1.5 text-sm text-slate-200 placeholder:text-slate-500 focus:border-emerald-500/50 focus:outline-none"
            />
          </div>
        </div>

        {filtered.length === 0 ? (
          <div className="card mt-4 flex flex-col items-center gap-2 px-6 py-12 text-center">
            <div className="text-3xl">🔭</div>
            <div className="text-sm font-semibold text-slate-300">Nothing here yet</div>
            <div className="max-w-sm text-xs text-slate-500">
              {query || tab !== "all"
                ? "No candidates match this filter."
                : "Run the pipeline to discover trending products — they will appear here for review."}
            </div>
          </div>
        ) : (
          <div className="mt-4 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {filtered.map((c) => (
              <CandidateCard key={c.id} c={c} onAction={onAction} busy={busyId === c.id} />
            ))}
          </div>
        )}
      </section>

      {/* ── Integrations + digest ──────────────────────────────── */}
      <section className="mt-8 grid gap-4 lg:grid-cols-3">
        <div className="card p-4 lg:col-span-2">
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-300">🔌 Integrations</h2>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            {data.integrations.map((i) => (
              <div key={i.key} className="flex items-start justify-between gap-2 rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2.5">
                <div>
                  <div className="flex items-center gap-2 text-sm font-medium text-slate-200">
                    {i.label}
                    <span className={`chip ${i.live ? "bg-emerald-500/15 text-emerald-300" : "bg-slate-500/15 text-slate-400"}`}>
                      {i.live ? "live" : "demo"}
                    </span>
                  </div>
                  <div className="mt-0.5 text-xs text-slate-500">{i.stage} · {i.detail}</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="card p-4">
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-300">📨 Latest digest</h2>
          {data.digests[0] ? (
            <div className="mt-3 space-y-2">
              <div className="text-xs text-slate-400">{new Date(data.digests[0].created_at).toLocaleString()}</div>
              <div className="text-sm font-semibold text-slate-200">{data.digests[0].subject}</div>
              <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-lg border border-white/[0.06] bg-slate-950/60 p-3 text-[11px] leading-relaxed text-slate-300">
                {data.digests[0].text}
              </pre>
              <div className="flex gap-1.5">
                {data.digests[0].channels.map((c) => (
                  <span key={c.name} className={`chip ${c.ok ? "bg-emerald-500/15 text-emerald-300" : "bg-rose-500/15 text-rose-300"}`}>
                    {c.name} {c.ok ? "✓" : "✗"}
                  </span>
                ))}
              </div>
            </div>
          ) : (
            <p className="mt-3 text-xs text-slate-500">
              No digests yet. They are generated automatically by the daily cron (top 5 candidates + dashboard link) or
              on demand via <b>Send digest</b>.
            </p>
          )}
        </div>
      </section>

      {/* ── Toast ──────────────────────────────────────────────── */}
      {toast && (
        <div className="fixed bottom-6 left-1/2 z-50 -translate-x-1/2 rounded-xl border border-emerald-500/30 bg-slate-900/95 px-5 py-3 text-sm font-medium text-emerald-200 shadow-2xl">
          {toast}
        </div>
      )}
    </main>
  );
}
