import { NextResponse } from "next/server";
import { getDb } from "@/lib/store";
import { integrationStatus, pipelineMode, config } from "@/lib/env";
import { SOURCES } from "@/lib/sources";

export const dynamic = "force-dynamic";

export async function GET() {
  const db = await getDb();
  return NextResponse.json({
    now: new Date().toISOString(),
    mode: pipelineMode(),
    integrations: integrationStatus(),
    config: {
      scoreThreshold: config.scoreThreshold,
      topNPerWeek: config.topNPerWeek,
      dashboardUrl: config.dashboardUrl,
    },
    sources: SOURCES,
    stats: {
      raw_items: db.raw_trend_feed.length,
      candidates: db.scored_candidates.length,
      pending: db.scored_candidates.filter((c) => c.status === "pending").length,
      approved: db.scored_candidates.filter((c) => c.status === "approved").length,
      rejected: db.scored_candidates.filter((c) => c.status === "rejected").length,
      avg_score: db.scored_candidates.length
        ? db.scored_candidates.reduce((a, c) => a + c.scores.total, 0) / db.scored_candidates.length
        : 0,
    },
    candidates: [...db.scored_candidates].sort((a, b) => b.scores.total - a.scores.total),
    runs: [...db.runs].reverse().slice(0, 6),
    digests: [...db.digests].reverse().slice(0, 3),
  });
}
