// Vercel Cron (Stage 5): weekly full sweep across every discovery source
// (TikTok daily cadence already runs separately; this covers the weekly set).

import { NextRequest, NextResponse } from "next/server";
import { runPipeline } from "@/lib/pipeline";
import { config } from "@/lib/env";
import { SOURCES } from "@/lib/sources";

export const dynamic = "force-dynamic";
export const maxDuration = 300;

function authorized(req: NextRequest): boolean {
  if (!config.cronSecret) return true;
  return req.headers.get("authorization") === `Bearer ${config.cronSecret}`;
}

export async function GET(req: NextRequest) {
  if (!authorized(req)) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const weekly = SOURCES.filter((s) => s.frequency === "weekly").map((s) => s.key);
  const run = await runPipeline({ sources: weekly, trigger: "cron:weekly" });
  return NextResponse.json({ run });
}
