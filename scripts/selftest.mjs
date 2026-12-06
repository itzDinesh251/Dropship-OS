// Stage 2 self-test: pHash robustness + candidate identity adoption + weekly
// queue semantics + representative-name hygiene.
// Run: node --experimental-strip-types --import ./scripts/register-ts.mjs scripts/selftest.mjs

process.env.DATA_DIR = `/tmp/trendscout-selftest-${Date.now()}`;

const { promises: fs } = await import("fs");
const jpeg = (await import("jpeg-js")).default;
const { perceptualHash, hamming } = await import("../src/lib/imagehash.ts");
const { mergeRawItems } = await import("../src/lib/dedupe.ts");
const { scoreProducts, engagementScore } = await import("../src/lib/scoring.ts");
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

// 2c. cross-platform thumbnails: a 1:1 thumb and a 2:3 thumb of the SAME
// portrait photo must hash close together (both square out to the same center).
const pw = img.height, ph = img.width; // transpose → portrait 2:3
const portrait = new Uint8Array(pw * ph * 4);
for (let y = 0; y < ph; y++) {
  for (let x = 0; x < pw; x++) {
    const src = (x * img.width + y) * 4;
    const dst = (y * pw + x) * 4;
    portrait[dst] = img.data[src];
    portrait[dst + 1] = img.data[src + 1];
    portrait[dst + 2] = img.data[src + 2];
    portrait[dst + 3] = img.data[src + 3];
  }
}
const reP = jpeg.encode({ data: portrait, width: pw, height: ph }, 70);
await fs.writeFile("tmp-selftest/portrait23.jpg", reP.data);
const hPortrait = await perceptualHash("tmp-selftest/portrait23.jpg");
// 1:1 platform thumb = center square of the same photo
const sq = new Uint8Array(pw * pw * 4);
const sy = Math.floor((ph - pw) / 2);
for (let y = 0; y < pw; y++) {
  const src = ((y + sy) * pw) * 4;
  sq.set(portrait.subarray(src, src + pw * 4), y * pw * 4);
}
const reS = jpeg.encode({ data: sq, width: pw, height: pw }, 70);
await fs.writeFile("tmp-selftest/portrait11.jpg", reS.data);
const hSquare = await perceptualHash("tmp-selftest/portrait11.jpg");
const dAspect = hamming(hPortrait, hSquare);
check("1:1 vs 2:3 thumbs of same photo hash together (≤4)", dAspect <= 4, `d=${dAspect}`);

// ── 3. Hash-version safety ──────────────────────────────────────────────────
check(
  "legacy/other-algo hashes incomparable",
  hamming(h1, "0101010101010101010101010101010101010101010101010101010101010101") === Infinity,
);

// ── 4. Candidate identity adoption (review continuity) ─────────────────────
const mk = (id, name, itemIds, opts = {}) => ({
  id,
  product_name: name,
  canonical_key: id,
  platforms: ["TikTok"],
  content_links: [],
  thumbnail_image_url: THUMB,
  engagement_metrics: { views: 100 },
  scores: { engagement_growth_rate: 0.5, cross_platform_mentions: 0.5, google_trends_momentum: 0.5, total: opts.total ?? 0.5 },
  suppliers: [],
  status: "pending",
  merged_item_ids: itemIds,
  first_seen: "2026-12-01T00:00:00.000Z",
  last_seen: "2026-12-06T00:00:00.000Z",
  date_scored: opts.dateScored ?? new Date().toISOString(),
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

// ── 5. Weekly queue semantics ("top 20 per week above a threshold") ─────────
const lastWeekIso = new Date(Date.now() - 9 * 86_400_000).toISOString();
await store.upsertCandidates([
  mk("cand_week_old", "Old Week Item", ["o1"], { dateScored: lastWeekIso, total: 0.95 }),
  mk("cand_week_now", "This Week Item", ["w1"], { total: 0.7 }),
]);
const resWeek = await store.reconcileCandidates(
  [mk("cand_hot_new", "Hot New Item", ["h1"], { total: 0.8 })],
  { topN: 20 },
);
const idsW = (await store.getDb()).scored_candidates.map((c) => c.id);
check("new scored row kept", idsW.includes("cand_hot_new"));
check("this-week pending carried over when a run skips it", idsW.includes("cand_week_now"), idsW.join(","));
check("prior-week unreviewed row drops", !idsW.includes("cand_week_old"));
check("weekRetained reports carry-over", resWeek.weekRetained >= 1, `n=${resWeek.weekRetained}`);

// the weekly queue keeps the week's TOP_N by score — not everything
await store.reconcileCandidates(
  [
    mk("cand_cap_a", "Cap A", ["ca"], { total: 0.9 }),
    mk("cand_cap_b", "Cap B", ["cb"], { total: 0.6 }),
  ],
  { topN: 2 },
);
const capIds = (await store.getDb()).scored_candidates.map((c) => c.id);
check(
  "weekly cap keeps the week's top-N by score",
  capIds.includes("cand_cap_a") && capIds.includes("cand_hot_new"),
  capIds.join(","),
);
check("weekly cap drops lowest-scored pending", !capIds.includes("cand_fresh") && !capIds.includes("cand_cap_b"));
check("reviewed rows survive the cap", capIds.includes("cand_old"));

// ── 6. Representative-name hygiene (flows into display + import title) ─────
const sharedHash = "p2:" + "0101".repeat(16);
const rawRow = (id, name) => ({
  id,
  product_name: name,
  source_platform: "TikTok",
  content_url: `https://example.com/${id}`,
  engagement_metrics: { views: 1000, likes: 10 },
  thumbnail_image_url: "tmp-selftest/bright.jpg",
  date_scraped: new Date().toISOString(),
  date_first_seen: new Date().toISOString(),
  image_hash: sharedHash,
  keyword: "led sunset projection lamp",
});
const clusters = await mergeRawItems([
  rawRow("r1", "LED Sunset Projection Lamp"),
  rawRow("r2", "LED Sunset Projection Lamp with Remote Control 2024 New Hot Sale Free Shipping Best Quality Top"),
]);
check("paragraph name joins cluster via same photo", clusters.length === 1);
check(
  "clean title wins representative slot",
  clusters[0]?.canonical_name === "LED Sunset Projection Lamp",
  clusters[0]?.canonical_name,
);

// ── 7. Scoring math + ISO-week calendar locks ──────────────────────────────
check("engagement weights = views+2·likes+4·comments+3·shares+25·sold",
  engagementScore({ views: 1, likes: 1, comments: 1, shares: 1, sold_count: 1 }) === 35);

check("isoWeekKey: mid-year Sunday", store.isoWeekKey(new Date("2026-12-06T12:00:00Z")) === "2026-W49");
check("isoWeekKey: year boundary rolls back", store.isoWeekKey(new Date("2021-01-01T12:00:00Z")) === "2020-W53");
check("isoWeekKey: Jan 1 Thursday starts W01", store.isoWeekKey(new Date("2026-01-01T12:00:00Z")) === "2026-W01");
check("isoWeekKey: 53-week year end", store.isoWeekKey(new Date("2026-12-31T12:00:00Z")) === "2026-W53");

const mkProduct = (key, name, opts = {}) => ({
  canonical_key: key,
  canonical_name: name,
  thumbnail_image_url: "",
  items: [{ id: `${key}_i1`, baseline_engagement_score: opts.baseline ?? 100, engagement_metrics: { views: opts.views ?? 10100 } }],
  platforms: opts.platforms ?? ["TikTok", "IG", "FB Ads"],
  content_links: [],
  engagement_metrics: { views: opts.views ?? 10100 },
  seller_info: undefined,
  keyword: opts.keyword ?? name.toLowerCase(),
  first_seen: new Date(Date.now() - 86_400_000).toISOString(),
  last_seen: new Date().toISOString(),
});

// single-product cohort → growth term exactly 1 → total = 0.4·1 + 0.3·1 + 0.3·0.5
const one = scoreProducts(
  [mkProduct("p1", "Sunset Projection Lamp", { keyword: "sunset projection lamp" })],
  [{ keyword: "sunset projection lamp", momentum: 50 }],
  { threshold: 0, topN: 20 },
);
check("weighted formula exact (0.4+0.3+0.15=0.85)", one[0]?.scores.total === 0.85, String(one[0]?.scores.total));

// multiple matching signals → strongest wins
const maxM = scoreProducts(
  [mkProduct("p2", "Stainless Steel Ice Face Roller", { keyword: "ice face roller" })],
  [
    { keyword: "ice face", momentum: 20 },
    { keyword: "ice face roller", momentum: 80 },
    { keyword: "face roller", momentum: 60 },
  ],
  { threshold: 0, topN: 20 },
);
check("momentum takes strongest matching signal", maxM[0]?.scores.google_trends_momentum === 0.8, String(maxM[0]?.scores.google_trends_momentum));

// word-boundary: "fan" must NOT match "fantastic …"
const bounded = scoreProducts(
  [mkProduct("p3", "Fantastic Galaxy Star Projector", { keyword: "galaxy star projector" })],
  [{ keyword: "fan", momentum: 90 }],
  { threshold: 0, topN: 20 },
);
check("momentum is word-boundary safe (fan vs fantastic)",
  bounded[0]?.scores.google_trends_momentum === 0, String(bounded[0]?.scores.google_trends_momentum));

// threshold gate
const weak = scoreProducts(
  [mkProduct("p4", "Car Seat Gap Filler", { platforms: ["Amazon"], baseline: 0, views: 0, keyword: "seat gap filler" })],
  [],
  { threshold: 0.35, topN: 20 },
);
check("below-threshold candidate is dropped", weak.length === 0);

// topN cap keeps the strongest growers
const capped = scoreProducts(
  [
    mkProduct("c1", "Neck Fan Cooler", { keyword: "neck fan cooler", views: 30100 }),
    mkProduct("c2", "Sunrise Alarm Clock", { keyword: "sunrise alarm clock", views: 20100 }),
    mkProduct("c3", "Pet Grooming Brush", { keyword: "pet grooming brush", views: 10100 }),
  ],
  [],
  { threshold: 0, topN: 2 },
);
check("topN caps the scored queue", capped.length === 2);
check("topN keeps the strongest growers", capped[0]?.canonical_key === "c1" && capped[1]?.canonical_key === "c2");

// growth = delta above the discovery snapshot, not absolute volume
const race = scoreProducts(
  [
    mkProduct("g1", "Heatless Curling Set", { keyword: "heatless curling set", baseline: 10, views: 20010 }),
    mkProduct("g2", "Juicer Blender Cup", { keyword: "juicer blender cup", baseline: 500000, views: 510000 }),
  ],
  [],
  { threshold: 0, topN: 20 },
);
check("growth measures delta above baseline (not volume)", race[0]?.canonical_key === "g1", race.map((r) => r.canonical_key).join(","));

// ── 8. Stage 3 sourcing: domain safety + spec ranking ───────────────────────
const { domainAllowed, rankScore, filterAndRank } = await import("../src/lib/sourcing.ts");

check("allowlisted marketplace passes", domainAllowed("https://www.aliexpress.com/item/123.html"));
check("subdomains pass (m./item.)", domainAllowed("https://m.aliexpress.com/item/1") && domainAllowed("https://item.alibaba.com/x"));
check("suffix spoof blocked (evilaliexpress.com)", !domainAllowed("https://evilaliexpress.com/x"));
check("suffix spoof blocked (aliexpress.com.evil.com)", !domainAllowed("https://aliexpress.com.evil.com/x"));
check("retailers denied incl. subdomains", !domainAllowed("https://smile.amazon.com/dp/X") && !domainAllowed("https://www.target.com/p/x") && !domainAllowed("https://walmart.com/ip/x"));
check("creator storefronts denied", !domainAllowed("https://mystore.myshopify.com/p/1") && !domainAllowed("https://stan.store/x") && !domainAllowed("https://beacons.ai/x") && !domainAllowed("https://linktr.ee/x"));
check("garbage URLs fail closed", !domainAllowed("not a url") && !domainAllowed("https://") && !domainAllowed(""));

const sup3 = (url, price, rating, sold, currency = "USD", priceUsd = null) => ({
  supplier_name: "S", supplier_domain: "d", supplier_url: url, price, currency,
  moq: 1, shipping_time: "7-15 days", rating, sold_count: sold, rank_score: 0,
  price_usd: priceUsd !== null ? priceUsd : (currency === "USD" ? price : null),
});
check("rank = rating*sold/price", rankScore(sup3("https://x", 10, 4, 500)) === 200);
check("unpriced supplier ranks last (not first)", rankScore(sup3("https://x", 0, 5, 9999)) === 0);
check("missing rating/sold ranks last", rankScore(sup3("https://x", 10, 0, 0)) === 0);

const ranked = filterAndRank([
  sup3("https://www.aliexpress.com/item/a", 10, 4, 500),      // 200 → #2
  sup3("https://www.amazon.com/dp/B0X", 1, 5, 99999),         // denied
  sup3("https://www.aliexpress.com/item/b", 10, 5, 1000),     // 500 → #1
  sup3("https://cjdropshipping.com/product/p-x", 5, 4, 200),  // 160 → #3
  sup3("https://www.aliexpress.com/item/c", 10, 1, 10),       // 1 → cut by top-3
  sup3("https://www.aliexpress.com/item/b", 10, 5, 1000),     // duplicate URL
]);
check("denied domains filtered out", ranked.every((r) => !r.supplier_url.includes("amazon")));
check("top-3 by rating*sold/price",
  ranked.length === 3 &&
  ranked[0].supplier_url.endsWith("/b") && ranked[1].supplier_url.endsWith("/a") && ranked[2].supplier_url.includes("cjdropshipping"),
  ranked.map((r) => r.supplier_url.split("/").pop()).join(","));
check("URL deduped", ranked.filter((r) => r.supplier_url.endsWith("/b")).length === 1);
check("rank_score normalized for display", ranked[0].rank_score === 1);

// ── FX: prices normalized to USD before ranking (free keyless rates) ────────
const { usdPrice, getUsdRates, setFxRatesForTests, resetFxRates } = await import("../src/lib/fx.ts");
const close = (a, b) => Math.abs(a - b) < 1e-9;
check("USD passes through with no rates", usdPrice(12.4, "USD", null) === 12.4);
check("non-USD without rates → unknown (never guessed)", usdPrice(720, "CNY", null) === null);
check("non-USD converts via rate table", close(usdPrice(720, "CNY", { CNY: 7.2 }), 100));
check("unknown currency with rates → unknown", usdPrice(50, "XYZ", { CNY: 7.2 }) === null);
check("unpriced → unknown", usdPrice(0, "USD", null) === null && usdPrice(5, "CNY", null) === null);

setFxRatesForTests({ CNY: 7.2 });
check("rate cache serves injected snapshot without network",
  await (async () => { const r = await getUsdRates(); return r && r.CNY === 7.2; })());
const fxRanked = filterAndRank([
  sup3("https://www.aliexpress.com/item/usd", 200, 5, 8000),            // $200 → 200
  sup3("https://www.1688.com/offer/cny.html", 720, 4.8, 5000, "CNY"),   // ¥720 → $100 → 240
], { CNY: 7.2 });
check("FX flips rank order (¥720 beats $200 after conversion)",
  fxRanked[0].supplier_url.includes("1688") && close(fxRanked[0].price_usd, 100) && close(fxRanked[1].price_usd, 200),
  JSON.stringify(fxRanked.map((r) => [r.supplier_url, r.price_usd])));
resetFxRates();
const noFxRanked = filterAndRank([
  sup3("https://www.aliexpress.com/item/usd", 200, 5, 8000),
  sup3("https://www.1688.com/offer/cny.html", 720, 4.8, 5000, "CNY"),
]);
check("unconvertible non-USD ranks last (never raw-compared)",
  noFxRanked[0].supplier_url.includes("aliexpress") && noFxRanked[0].rank_score === 1 && noFxRanked[1].rank_score === 0);
check("rankScore keys on price_usd, not raw price",
  rankScore(sup3("https://x", 720, 4.8, 5000, "CNY", 100)) === 240 &&
  rankScore(sup3("https://x", 720, 4.8, 5000, "CNY", null)) === 0);

// supplier data must survive re-score (upsert with empty suppliers from scoreProducts)
await store.updateCandidate("cand_old", {
  suppliers: [sup3("https://www.aliexpress.com/item/kept", 12, 4.8, 5000)],
});
await store.upsertCandidates([{ ...mk("cand_old", "LED Sunset Lamp", ["a", "b", "c"]), suppliers: [] }]);
const keptSup = (await store.getDb()).scored_candidates.find((c) => c.id === "cand_old")?.suppliers ?? [];
check("supplier data survives re-score", keptSup.length === 1 && keptSup[0].supplier_url.includes("/kept"));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail > 0 ? 1 : 0);
