# 🎯 TrendScout — Automated Product-Research Pipeline for Dropshipping

**Zero manual searching.** TrendScout scans social platforms on a schedule, dedupes &
scores trending products, auto-sources wholesale suppliers via reverse image search,
and hands you one review dashboard where your only job is **Approve ✅ / Reject ❌**.
Approving auto-imports the product as a **Shopify draft** via AutoDS/DSers — ready to publish.

```
┌─────────────┐   ┌──────────────┐   ┌──────────────┐   ┌──────────────┐   ┌────────────┐
│  STAGE 1    │ → │   STAGE 2    │ → │   STAGE 3    │ → │   STAGE 4    │ → │  STAGE 5   │
│  Discovery  │   │ Dedup+Score  │   │ Auto-Source  │   │ Review+Import│   │ Sched+Alert│
│ TikTok Shop │   │ pHash+fuzzy  │   │ AliExpress   │   │ Dashboard    │   │ Cron 24h   │
│ IG/FB Ads   │   │ 0.4/0.3/0.3  │   │ CJ/Spocket   │   │ Approve →    │   │ Slack/TG/  │
│ Pinterest   │   │ → Scored_    │   │ Zendrop/1688 │   │ Shopify      │   │ Email top 5│
│ Trends/Amzn │   │   Candidates │   │ top-3 / row  │   │   draft      │   │            │
│ Reddit      │   │              │   │              │   │              │   │            │
└─────────────┘   └──────────────┘   └──────────────┘   └──────────────┘   └────────────┘
```

## Quick start

```bash
npm install
npm run dev          # → http://localhost:3000

# Stage 2 integrity self-test (hash robustness, identity + weekly queue, scoring math):
node --experimental-strip-types --import ./scripts/register-ts.mjs scripts/selftest.mjs
```

That's it — with no API keys the app runs in **DEMO mode** with a realistic seeded
feed (realistic products, engagement, thumbnails, and wholesale supplier matches)
so every stage is exercisable end to end. Click **▶ Run pipeline** to watch
Stages 1–3 execute, then Approve a candidate to see the import payload.

To go **LIVE**, copy `.env.example` → `.env` and fill in the keys you have (see below).
Integrations switch to live independently — the Integrations panel on the dashboard
shows which mode each one is in.

## The pipeline

### Stage 1 — Discovery (social trend scraping)

| Source | Frequency | Tool |
|---|---|---|
| TikTok Shop / Creative Center | **daily** | Apify `clockwork~tiktok-shop-scraper` |
| Instagram + Facebook Ads | weekly | Minea API, or Apify `apify~facebook-ads-scraper` |
| Pinterest Trends | weekly | Pinterest Trends API v5 (`/trends/keywords/{region}/top/{trend_type}`), or Apify scraper |
| Amazon Movers & Shakers + Google Trends | weekly | Apify `epctex~google-trends-scraper` (interest) + `junglee~amazon-crawler` (demand cross-check) |
| Reddit niche subreddits | weekly | Apify `trudax~reddit-scraper` (PRAW-compatible mapping) |

Sources run **in parallel** with per-source failure isolation: a live source that
errors is logged and skipped — synthetic demo rows are **never** mixed into a
live feed.

Every item is normalized into one schema and appended to **`Raw_Trend_Feed`**:

```jsonc
{
  "product_name": "LED Sunset Projection Lamp",
  "source_platform": "TikTok",            // TikTok / IG / FB Ads / Pinterest / Reddit / Amazon
  "content_url": "https://www.tiktok.com/@…/video/…",  // DIRECT proof-of-demand link
  "engagement_metrics": { "views": 4820000, "likes": 612000, "comments": 18400, "sold_count": 21500 },
  "thumbnail_image_url": "…",             // used for reverse image search in Stage 3
  "date_scraped": "…"
}
```

### Stage 2 — Deduplication & scoring

- **Perceptual hash**: thumbnails are decoded (pure-JS jpeg/png) and hashed with
  a **DCT pHash** (center-crop square → 32×32 grayscale → DCT → 8×8 low-frequency
  block → median threshold, `"p2:"`-versioned). Hamming distance ≤ 12 flags the
  same product photo across platforms (`src/lib/imagehash.ts`) — the center-crop
  step makes 1:1 and 2:3 platform thumbnails of the same photo hash together.
  Hashes are computed **at ingest** and persisted on each row, so later runs
  never re-fetch thumbnails; hashes from older algorithm versions are never
  compared (they fall back to name matching until re-ingested).
- **Fuzzy name matching**: token Jaccard + Levenshtein ratio (≥ 0.72) catches the
  same product under different names ("Heatless Curling Rod Headband" vs
  "Heatless Curling Set"). Union-find clusters both signals (`src/lib/dedupe.ts`)
  with upper-bound pruning that skips provably-unlinkable pairs, keeping the
  O(n²) scan cheap at live-feed scale.
  The cluster's representative name prefers clean product titles (≤ 8 words) over
  UGC/Reddit title paragraphs — it becomes the dashboard label **and the Shopify
  import title**. Candidate ids are stable across runs: when a cluster's shape
  changes (a longer name joins), the candidate **adopts the id of the overlapping
  previous candidate** (≥ 0.5 of `merged_item_ids`), so review status and import
  records survive.
- **Weighted score** (`src/lib/scoring.ts`):

  ```
  score = engagement_growth_rate × 0.4
        + cross_platform_mentions  × 0.3
        + google_trends_momentum   × 0.3
  ```

  Growth is measured **above the discovery-time snapshot**: each raw row keeps a
  `baseline_engagement_score` captured at first observation (demo rows carry a
  seed baseline; live rows snapshot their first-seen metrics), so
  `engagement_growth_rate` is genuine growth, not absolute volume. It is then
  cohort-normalized (log scale against the cohort's 90th-percentile growth
  rate, so one runaway outlier can't crush every other product's growth
  term), cross-platform saturates at 3 platforms, momentum comes from the Google
  Trends / Amazon signals captured in Stage 1 (strongest matching signal wins,
  word-boundary matched so "fan" can't match "fantastic"). Only
  items above `SCORE_THRESHOLD` (default
  0.35) survive, capped at `TOP_N_PER_WEEK` (default 20) → **`Scored_Candidates`**.
  The candidate table is **reconciled** every run with weekly queue semantics
  (spec: "keep the top 20 candidates per week above a threshold"): the pending
  review queue holds the current ISO week's top `TOP_N_PER_WEEK` by score —
  candidates scored earlier in the week stay reviewable even if a later run
  doesn't re-surface them (no intra-week churn loss), unreviewed rows from
  earlier weeks drop, and reviewed (approved/rejected) rows are kept as history.
- **Retention**: raw rows older than `RAW_RETENTION_DAYS` (default 45) are pruned
  after discovery, bounding storage and keeping the O(n²) cluster scan fast.

### Stage 3 — Auto-sourcing (supplier matching)

Each candidate's thumbnail goes through **reverse image search** against
wholesale/dropship marketplaces only:

- **Allowlist**: `aliexpress.com`, `cjdropshipping.com`, `spocket.co`, `zendrop.com`, `1688.com`, `alibaba.com`
- **Denylist**: retailers (`amazon.com`, `walmart.com`, `target.com`, `ebay.com`, `etsy.com`, …)
  and influencer/creator storefronts (`myshopify.com`, `shopify.com`, `stan.store`,
  `beacons.ai`, `gumroad.com`, `linktr.ee`, `poshmark.com`, `depop.com`)

Domain matching is **boundary-safe** (deny wins; `m.aliexpress.com` passes,
`evilaliexpress.com` and `aliexpress.com.evil.com` do not) and fails closed on
unparseable URLs. Each match captures `supplier_name, supplier_url, price, MOQ,
shipping_time, rating, sold_count`. Multiple matches are ranked by the spec
formula **`rating × sold_count / price`** and the **top 3** are attached to the
row as `supplier_1_link`, `supplier_1_price`, … (`src/lib/sourcing.ts`). Ranking
is honest: missing/zero price or absent ratings/sold counts rank **last**, never
fabricated. Prices are **normalized to USD before ranking** with free keyless FX
rates (`open.er-api.com`, ECB via `frankfurter.app`; `src/lib/fx.ts`) — a ¥720
quote and a $200 quote compare fairly ($100 vs $200). The policy never guesses:
a non-USD price with no known rate converts to unknown and ranks **last**, and
the dashboard still shows the raw quote (`720 CNY · unconverted`). Suggested
retail on import is likewise computed from the USD-normalized cost. Supplier
data survives re-scoring; demo suppliers appear in demo
mode only — live mode with empty results stays empty and retries next run.

### Stage 4 — Review dashboard (human-in-the-loop)

Per candidate: ✅ name + thumbnail · ▶️ clickable proof-of-demand links (video/reel/ad/post) ·
📈 score breakdown + platforms · 🛒 supplier rows with price/MOQ/shipping/rating and
**Buy ↗** links · ⬜ **Approve** / ❌ **Reject**.

**Approve** triggers the import webhook (`src/lib/importer.ts`) which creates a
**draft product** (title, images, generated description, supplier link, keystone
pricing suggestion) via the first configured provider:

1. **Shopify Admin API** (`SHOPIFY_STORE` + `SHOPIFY_ADMIN_TOKEN`) → real draft product
2. **AutoDS webhook** (`AUTODS_WEBHOOK_URL`)
3. **DSers webhook** (`DSERS_WEBHOOK_URL`)
4. none → simulated import with a full payload preview (demo)

External automations can also drive reviews: `POST /api/webhooks/approve`
with `{ "candidate_id": "cand_…", "action": "approve" }` (optional `X-Webhook-Secret`).

### Stage 5 — Scheduling & alerts

- `vercel.json` crons: **daily 06:00 UTC** (`/api/cron/daily` → TikTok set + full
  rescore/resourcing + digest) and **weekly Mon 07:00 UTC** (`/api/cron/weekly` →
  the weekly sources). Protect with `CRON_SECRET`.
- **Daily digest** with the **top 5 new candidates** + dashboard deep links →
  Slack webhook / Telegram bot / email webhook (or recorded in-app when none is
  configured). Sent by the daily cron, or on demand via **Send digest** /
  `POST /api/digest/send`.

## API surface

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/state` | Full dashboard state (stats, candidates, runs, digests, integrations) |
| `POST` | `/api/scan` | Run Stages 1–3 now (`{ "sources": ["tiktok"] }` optional) |
| `PATCH` | `/api/candidates/:id` | `{ "action": "approve" \| "reject" \| "reset" }` |
| `POST` | `/api/webhooks/approve` | Inbound approve webhook for n8n/Airtable/Make |
| `GET` | `/api/cron/daily` | Daily cron: pipeline + digest (Bearer `CRON_SECRET`) |
| `GET` | `/api/cron/weekly` | Weekly full sweep (Bearer `CRON_SECRET`) |
| `POST` | `/api/digest/send` | Build + send digest now |
| `GET` | `/api/health` | Liveness + current mode |

## Environment

See [`.env.example`](.env.example) for the full annotated list. Highlights:

| Variable | Enables |
|---|---|
| `APIFY_TOKEN` | All Stage 1 scrapers + AliExpress reverse image search (switches to LIVE) |
| `MINEA_API_KEY` | Minea ad-spy for IG/FB ads |
| `PINTEREST_ACCESS_TOKEN` | Pinterest Trends API |
| `SCORE_THRESHOLD` / `TOP_N_PER_WEEK` | Scoring gate (default 0.35 / 20) |
| `CJDROPSHIPPING_API_KEY`, `SPOCKET_API_KEY`, `ZENDROP_API_KEY` | Extra supplier APIs |
| `SHOPIFY_STORE` + `SHOPIFY_ADMIN_TOKEN` | Approve → real Shopify draft |
| `AUTODS_WEBHOOK_URL` / `DSERS_WEBHOOK_URL` | Approve → AutoDS/DSers import |
| `CRON_SECRET` | Protects `/api/cron/*` |
| `SLACK_WEBHOOK_URL` / `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` / `EMAIL_WEBHOOK_URL` | Digest channels |
| `AIRTABLE_API_KEY` + `AIRTABLE_BASE_ID` | Mirror runs into Airtable (below) |
| `GOOGLE_SHEETS_WEBHOOK_URL` | Mirror runs into Google Sheets via Apps Script (below) |
| `RAW_RETENTION_DAYS` | Raw feed retention window (default 45) |

## Airtable / Google Sheets output (spec tables)

Every pipeline run is mirrored into two tables — **`Raw_Trend_Feed`** and
**`Scored_Candidates`** — via whichever sink(s) you configure:

**Airtable** (`AIRTABLE_API_KEY` + `AIRTABLE_BASE_ID`):
- **`Raw_Trend_Feed`** — `product_name, source_platform, content_url, views, likes,
  comments, shares, sold_count, thumbnail_image_url, seller_info, date_scraped`
- **`Scored_Candidates`** — `product_name, platforms, content_url, score, engagement_growth_rate,
  cross_platform_mentions, google_trends_momentum, thumbnail_image_url, status, date_scored,
  supplier_1_link, supplier_1_price (USD-normalized), supplier_1_name, supplier_1_moq, … supplier_3_*`

**Google Sheets** (`GOOGLE_SHEETS_WEBHOOK_URL`) — zero-infra mirror: create a Sheet
with two tabs named `Raw_Trend_Feed` and `Scored_Candidates`, attach this Apps Script
(`Extensions → Apps Script`), deploy as a web app ("Who has access: Anyone"), and
put its URL in the env var:

```js
function doPost(e) {
  const { table, rows } = JSON.parse(e.postData.contents);
  const sheet = SpreadsheetApp.getActive().getSheetByName(table);
  const keys = Object.keys(rows[0] || {});
  if (sheet.getLastRow() === 0) sheet.appendRow(keys);
  rows.forEach(r => sheet.appendRow(keys.map(k => r[k] ?? "")));
  return ContentService.createTextOutput("ok");
}
```

## n8n workflow (optional orchestration)

[`n8n/trendscout-workflow.json`](n8n/trendscout-workflow.json) is a single importable
workflow with labeled sticky notes per stage:

1. **Schedule Trigger** (daily 06:00) → parallel **Apify HTTP calls** per source
2. **Merge → Code node** (dedupe + weighted score) → **Airtable `Scored_Candidates`** —
   the code node mirrors the app engine: union-find over fuzzy name similarity
   (Jaccard + Levenshtein) and perceptual-hash Hamming distance on the
   precomputed `image_hash` field, baseline-summed growth rate, max trend
   momentum, threshold + top-20
3. **Reverse image search HTTP** → Code node (allowlist/denylist + FX-normalized
   `rating×sold/price` ranking) → Airtable `supplier_N_*` columns
4. **Webhook `trendscout-approve`** → AutoDS/DSers import HTTP node
5. **Digest code node** → Slack node (top 5 + dashboard link)

Import via *Workflows → Import from File*. Set `APIFY_TOKEN`, `AUTODS_WEBHOOK_URL`,
`DASHBOARD_URL` in the n8n environment. (The web app runs the same pipeline natively —
use n8n if you prefer external orchestration with Airtable as the review surface.)

## Storage

- **Local JSON store** (`data/trendscout.json`, auto-created; `/tmp/trendscout-data`
  on Vercel) mirrors the two table names above. Atomic writes, run history, digests.
- **Airtable mirror** for production-linked records + Airtable automation buttons.
- **Demo mode is stateful**: repeated runs grow engagement, new "emerging" products
  surface over subsequent runs, and review decisions persist.

## Trend Discovery Pipeline (Python)

A standalone Python package (`trend_discovery/`) that discovers trending/viral
products and feeds the agent — six sources, one schema, one score, one store:

| Source | What it pulls | Method |
| --- | --- | --- |
| TikTok Creative Center | popular hashtags (7-day) | Creative Radar API |
| Google Trends | rising queries + daily trends | explore → related-searches widget |
| Reddit | rising posts in r/dropship, r/ecommerce, … | PRAW (if keys set) or public JSON |
| Amazon Movers & Shakers | biggest sales-rank jumps | HTML parse (best-effort) |
| Pinterest Trends | trending searches/interests | page data-blob parse (best-effort) |
| YouTube | trending videos | `ytInitialData` parse, or Data API v3 |

- **Unified schema**: `{keyword, platform, category, volume_estimate, growth_rate,
  competition, timestamp, metadata}`
- **Score** = `growth_rate × 0.4 + volume × 0.3 + (1 − competition) × 0.3`, with
  growth normalized via a saturating curve and volume on a log10 scale
- **SQLite dedup** on `(keyword, platform, UTC day)`: re-runs update the row
  (max volume/growth/score, `times_seen += 1`) instead of inserting duplicates
- **Resilient**: per-domain 1–2 s rate limiting, exponential backoff (3 retries,
  1 → 2 → 4 s), `TrendBot/1.0` User-Agent, and per-source failure isolation —
  one dead source logs a warning and the run continues

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python run_pipeline.py --limit 15 --export trends.json
.venv/bin/python -m pytest tests/ -q        # 29 tests
```

Optional env: `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` (PRAW),
`YOUTUBE_API_KEY` (official API instead of page scrape).

## Project layout

```
app/                      # Next.js App Router (UI + API)
  dashboard.tsx           # Stage 4 review dashboard
  api/…                   # scan, state, candidates, webhooks, cron, digest
src/lib/
  types.ts                # unified schema
  pipeline.ts             # Stage 1→3 orchestrator + run log
  dedupe.ts               # Stage 2 clustering (pHash + fuzzy name)
  imagehash.ts            # DCT pHash perceptual hashing (pure JS)
  scoring.ts              # Stage 2 weighted scoring
  sourcing.ts             # Stage 3 reverse image search + domain rules
  importer.ts             # Stage 4 approve → Shopify/AutoDS/DSers
  digest.ts               # Stage 5 digest builder + channels
  store.ts / airtable.ts  # Raw_Trend_Feed / Scored_Candidates storage
  sources/                # Stage 1 adapters (tiktok, meta-ads, pinterest, trends, reddit)
  demo/seed.ts            # demo feed generator
n8n/trendscout-workflow.json
vercel.json               # daily + weekly crons
```

## Deploy (Vercel)

```bash
vercel --prod
```

Crons in `vercel.json` activate automatically; set `CRON_SECRET`, `DASHBOARD_URL`,
and your integration keys in the project env. The JSON store lands in `/tmp` on
Vercel — configure the Airtable mirror for durable production storage.
