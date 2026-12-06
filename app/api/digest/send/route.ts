import { NextResponse } from "next/server";
import { sendDigest } from "@/lib/digest";

export const dynamic = "force-dynamic";
export const maxDuration = 60;

export async function POST() {
  const digest = await sendDigest();
  return NextResponse.json(digest);
}
