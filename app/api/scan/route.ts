import { NextRequest, NextResponse } from "next/server";
import { runPipeline } from "@/lib/pipeline";
import type { SourceKey } from "@/lib/types";

export const dynamic = "force-dynamic";
export const maxDuration = 300;

export async function POST(req: NextRequest) {
  let sources: SourceKey[] | undefined;
  try {
    const body = (await req.json()) as { sources?: SourceKey[] };
    if (Array.isArray(body.sources)) sources = body.sources;
  } catch {
    /* empty body is fine */
  }
  const run = await runPipeline({ sources, trigger: "dashboard" });
  return NextResponse.json(run);
}
