// Shared review action: approve (→ auto-import), reject, or reset to pending.
// Used by the dashboard PATCH handler and the inbound approve webhook.

import { getDb, updateCandidate } from "./store";
import { importCandidate } from "./importer";
import type { CandidateStatus, ScoredCandidate } from "./types";

export async function setCandidateStatus(
  id: string,
  action: "approve" | "reject" | "reset",
): Promise<ScoredCandidate | null> {
  const status: CandidateStatus =
    action === "approve" ? "approved" : action === "reject" ? "rejected" : "pending";

  if (action === "approve") {
    const db = await getDb();
    const cand = db.scored_candidates.find((c) => c.id === id);
    if (!cand) return null;
    const importRecord = await importCandidate(cand);
    return updateCandidate(id, { status, import: importRecord });
  }
  return updateCandidate(id, { status });
}
