// Vercel Cron (Stage 5): runs every 24h.
//   · Stage 1–3 for the DAILY sources (TikTok/Shop)
//   · full rescore + resourcing of the whole feed
//   · daily digest with the top 5 new candidates

import { NextRequest, NextResponse } from "next/server";
import { runPipeline } from "@/lib/pipeline";
import { sendDigest } from "@/lib/digest";
import { config } from "@/lib/env";
import { SOURCES } from "@/lib/sources";

export const dynamic = "force-dynamic";
export const maxDuration = 300;

function authorized(req: NextRequest): boolean {
  if (!config.cronSecret) return true; // dev / demo
  return req.headers.get("authorization") === `Bearer ${config.cronSecret}`;
}

export async function GET(req: NextRequest) {
  if (!authorized(req)) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const daily = SOURCES.filter((s) => s.frequency === "daily").map((s) => s.key);
  const run = await runPipeline({ sources: daily, trigger: "cron:daily" });
  const digest = await sendDigest();
  return NextResponse.json({ run, digest });
}
