// Stage 5 — Scheduling & alerts.
// Daily digest: top 5 new candidates + a link to the review dashboard, pushed
// to Slack / Telegram / Email. With no channel configured the digest is
// recorded in-app and shown on the dashboard.

import type { DigestRecord, ScoredCandidate } from "./types";
import { config } from "./env";
import { addDigest, newId } from "./store";

export interface BuiltDigest {
  subject: string;
  text: string;
  top: ScoredCandidate[];
}

export function buildDigest(candidates: ScoredCandidate[]): BuiltDigest {
  // Top 5 NEW candidates: pending, not yet imported, sorted by score.
  const top = candidates
    .filter((c) => c.status === "pending")
    .sort((a, b) => b.scores.total - a.scores.total)
    .slice(0, 5);
  const lines = top.map(
    (c, i) =>
      `${i + 1}. ${c.product_name} — score ${(c.scores.total * 100).toFixed(0)}/100 · ` +
      `${c.platforms.join(" + ")} · ${(c.engagement_metrics.views ?? 0).toLocaleString()} views · ` +
      `${c.suppliers[0] ? `from $${c.suppliers[0].price.toFixed(2)} (${c.suppliers[0].supplier_domain})` : "sourcing…"} · ` +
      `${config.dashboardUrl}/?q=${encodeURIComponent(c.product_name)}`,
  );
  const subject = `TrendScout daily digest — ${top.length} new candidate${top.length === 1 ? "" : "s"} waiting for review`;
  const text =
    `📈 ${subject}\n\n` +
    (lines.length ? lines.join("\n") : "No new candidates today — the pipeline is quiet.") +
    `\n\nReview dashboard: ${config.dashboardUrl}`;
  return { subject, text, top };
}

export async function sendDigest(): Promise<DigestRecord> {
  const { getDb } = await import("./store");
  const db = await getDb();
  const { subject, text, top } = buildDigest(db.scored_candidates);
  const channels: DigestRecord["channels"] = [];

  if (config.slackWebhook) {
    try {
      const res = await fetch(config.slackWebhook, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
        signal: AbortSignal.timeout(15_000),
      });
      channels.push({ name: "Slack", ok: res.ok, detail: res.ok ? undefined : `HTTP ${res.status}` });
    } catch (err) {
      channels.push({ name: "Slack", ok: false, detail: String(err) });
    }
  }

  if (config.telegram.token && config.telegram.chatId) {
    try {
      const res = await fetch(`https://api.telegram.org/bot${config.telegram.token}/sendMessage`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          chat_id: config.telegram.chatId,
          text,
          disable_web_page_preview: true,
        }),
        signal: AbortSignal.timeout(15_000),
      });
      channels.push({ name: "Telegram", ok: res.ok, detail: res.ok ? undefined : `HTTP ${res.status}` });
    } catch (err) {
      channels.push({ name: "Telegram", ok: false, detail: String(err) });
    }
  }

  if (config.emailWebhook) {
    try {
      const res = await fetch(config.emailWebhook, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ subject, text }),
        signal: AbortSignal.timeout(15_000),
      });
      channels.push({ name: "Email", ok: res.ok, detail: res.ok ? undefined : `HTTP ${res.status}` });
    } catch (err) {
      channels.push({ name: "Email", ok: false, detail: String(err) });
    }
  }

  if (channels.length === 0) {
    channels.push({ name: "In-app", ok: true, detail: "Recorded on dashboard (no alert channel configured)" });
  }

  const record: DigestRecord = {
    id: newId("digest"),
    created_at: new Date().toISOString(),
    subject,
    text,
    top_ids: top.map((c) => c.id),
    channels,
  };
  await addDigest(record);
  return record;
}
