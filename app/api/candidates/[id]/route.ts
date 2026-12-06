import { NextRequest, NextResponse } from "next/server";
import { setCandidateStatus } from "@/lib/review";

export const dynamic = "force-dynamic";
export const maxDuration = 60;

export async function PATCH(
  req: NextRequest,
  { params }: { params: { id: string } },
) {
  let action: "approve" | "reject" | "reset" = "approve";
  try {
    const body = (await req.json()) as { action?: string };
    if (body.action === "reject" || body.action === "reset" || body.action === "approve") {
      action = body.action;
    }
  } catch {
    /* default approve */
  }
  const updated = await setCandidateStatus(params.id, action);
  if (!updated) return NextResponse.json({ error: "candidate not found" }, { status: 404 });
  return NextResponse.json(updated);
}
