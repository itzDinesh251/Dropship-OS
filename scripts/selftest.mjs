// Stage 2 self-test: pHash robustness + candidate identity adoption.
// Run: node --experimental-strip-types scripts/selftest.mjs

process.env.DATA_DIR = `/tmp/trendscout-selftest-${Date.now()}`;

const { promises: fs } = await import("fs");
const jpeg = (await import("jpeg-js")).default;
const { perceptualHash, hamming } = await import("../src/lib/imagehash.ts");
const store = await import("../src/lib/store.ts");

let pass = 0;
let fail = 0;
const check = (name, ok, detail = "") => {
  console.log(`${ok ? "✓" : "✗"} ${name}${detail ? ` (${detail})` : ""}`);
  ok ? pass++ : fail++;
};

// ── 1. pHash basics ─────────────────────────────────────────────────────────
const THUMB = "public/thumbs/sunset-lamp.jpg";
const h1 = await perceptualHash(THUMB);
check("hash is version-prefixed pHash", Boolean(h1?.startsWith("p2:")), h1?.slice(0, 10));
check("deterministic (same input → same hash)", h1 === (await perceptualHash(THUMB)));

const h2 = await perceptualHash("public/thumbs/mini-blender.jpg");
const dDiff = hamming(h1, h2);
check("different products hash far apart", dDiff > 12, `d=${dDiff}`);

// ── 2. Perceptual robustness (this is what makes it a *perceptual* hash) ────
const buf = await fs.readFile(THUMB);
const img = jpeg.decode(buf, { useTArray: true });

// 2a. brightness shift + heavy JPEG recompression
const bright = Uint8Array.from(img.data);
for (let i = 0; i < bright.length; i += 4) {
  bright[i] = Math.min(255, bright[i] + 28);
  bright[i + 1] = Math.min(255, bright[i + 1] + 28);
  bright[i + 2] = Math.min(255, bright[i + 2] + 28);
}
const re = jpeg.encode({ data: bright, width: img.width, height: img.height }, 35);
await fs.writeFile("tmp-selftest/bright.jpg", re.data);
const hBright = await perceptualHash("tmp-selftest/bright.jpg");
const dBright = hamming(h1, hBright);
check("robust to brightness + recompression", dBright <= 8, `d=${dBright}`);

// 2b. realistic thumbnail crop (platforms trim up to ~10% of edges)
const s = Math.round(Math.min(img.width, img.height) * 0.9);
const x0 = Math.floor((img.width - s) / 2);
const y0 = Math.floor((img.height - s) / 2);
const crop = new Uint8Array(s * s * 4);
for (let y = 0; y < s; y++) {
  const src = ((y + y0) * img.width + x0) * 4;
  crop.set(img.data.subarray(src, src + s * 4), y * s * 4);
}
const re2 = jpeg.encode({ data: crop, width: s, height: s }, 60);
await fs.writeFile("tmp-selftest/crop.jpg", re2.data);
const hCrop = await perceptualHash("tmp-selftest/crop.jpg");
const dCrop = hamming(h1, hCrop);
check("robust to thumbnail crop ≤10% edges (≤12)", dCrop <= 12, `d=${dCrop}`);

// ── 3. Hash-version safety ──────────────────────────────────────────────────
check(
  "legacy/other-algo hashes incomparable",
  hamming(h1, "0101010101010101010101010101010101010101010101010101010101010101") === Infinity,
);

// ── 4. Candidate identity adoption (review continuity) ─────────────────────
const mk = (id, name, itemIds) => ({
  id,
  product_name: name,
  canonical_key: id,
  platforms: ["TikTok"],
  content_links: [],
  thumbnail_image_url: THUMB,
  engagement_metrics: { views: 100 },
  scores: { engagement_growth_rate: 0.5, cross_platform_mentions: 0.5, google_trends_momentum: 0.5, total: 0.5 },
  suppliers: [],
  status: "pending",
  merged_item_ids: itemIds,
  first_seen: "2026-12-01T00:00:00.000Z",
  last_seen: "2026-12-06T00:00:00.000Z",
  date_scored: new Date().toISOString(),
});

await store.upsertCandidates([mk("cand_old", "LED Sunset Lamp", ["a", "b", "c"])]);
await store.updateCandidate("cand_old", {
  status: "approved",
  import: { provider: "Shopify", external_id: "draft_x", demo: true, payload: {}, imported_at: new Date().toISOString() },
});

// Next run: a longer-named row joined the cluster → canonical slug changed…
const res = await store.reconcileCandidates([
  mk("cand_new_longer_name", "LED Sunset Projection Lamp with Remote Control", ["a", "b", "c", "d"]),
]);
const db = await store.getDb();
const row = db.scored_candidates.find((c) => c.id === "cand_old");
check("identity adopted despite new canonical key", Boolean(row), db.scored_candidates.map((c) => c.id).join(","));
check("review status preserved through cluster change", row?.status === "approved");
check("import record preserved", row?.import?.external_id === "draft_x");
check("no duplicate candidate rows", db.scored_candidates.length === 1);
check("earliest first_seen kept", row?.first_seen === "2026-12-01T00:00:00.000Z");
check("reconcile kept=1", res.kept === 1);

// Unrelated fresh cluster must NOT adopt anything
await store.reconcileCandidates([mk("cand_fresh", "Neck Fan", ["x", "y"])]);
const db2 = await store.getDb();
check("unrelated cluster gets a fresh id", db2.scored_candidates.some((c) => c.id === "cand_fresh"));
check("old reviewed row untouched", db2.scored_candidates.find((c) => c.id === "cand_old")?.status === "approved");

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail > 0 ? 1 : 0);
