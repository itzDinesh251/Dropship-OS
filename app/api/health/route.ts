import { NextResponse } from "next/server";
import { pipelineMode } from "@/lib/env";

export async function GET() {
  return NextResponse.json({ ok: true, service: "trendscout", mode: pipelineMode() });
}
