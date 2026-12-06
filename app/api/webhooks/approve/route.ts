// Inbound webhook: external automations (n8n / Airtable automation / Make)
// can approve→import a candidate without touching the dashboard.
//   POST /api/webhooks/approve
//   { "candidate_id": "cand_...", "action": "approve" }
// Optional auth: X-Webhook-Secret must match WEBHOOK_SECRET when configured.

import { NextRequest, NextResponse } from "next/server";
import { config } from "@/lib/env";
import { setCandidateStatus } from "@/lib/review";

export const dynamic = "force-dynamic";
export const maxDuration = 60;

export async function POST(req: NextRequest) {
  if (config.webhookSecret) {
    const provided = req.headers.get("x-webhook-secret");
    if (provided !== config.webhookSecret) {
      return NextResponse.json({ error: "invalid webhook secret" }, { status: 401 });
    }
  }
  let body: { candidate_id?: string; action?: string };
  try {
    body = (await req.json()) as { candidate_id?: string; action?: string };
  } catch {
    return NextResponse.json({ error: "invalid JSON body" }, { status: 400 });
  }
  const id = body.candidate_id;
  if (!id) return NextResponse.json({ error: "candidate_id required" }, { status: 400 });
  const action =
    body.action === "reject" ? "reject" : body.action === "reset" ? "reset" : "approve";
  const updated = await setCandidateStatus(id, action);
  if (!updated) return NextResponse.json({ error: "candidate not found" }, { status: 404 });
  return NextResponse.json({ ok: true, candidate: updated });
}
