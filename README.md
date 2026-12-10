# TrendScout

Automated dropshipping product-research pipeline — **pure Python, on-demand**.
One command runs discovery → dedupe & scoring → supplier sourcing → the review
sheet/dashboard. No n8n, no scheduler, no always-running service: run it when
you want fresh results and review the output in the dashboard or Google Sheet.

```bash
python main.py                  # run the full pipeline
python main.py --dry-run        # same, but write data/review_queue.csv locally
python main.py --demo           # force the demo catalog (no APIFY_TOKEN needed)
python main.py sync-approvals   # import rows marked "Approved" in the sheet
```

## Documentation & agent entry points

This README is the hub: read it first, then follow it into the knowledge base.
`ARENA.md` is the entry point for AI agents working in this repository; it
delegates to this README and the `docs/` set. `CODING_STANDARD.md` governs
engineering quality and is mandatory for all code changes.

| File | What it holds |
|---|---|
| [`ARENA.md`](ARENA.md) | Agent entry point — read before doing any work here |
| [`CODING_STANDARD.md`](CODING_STANDARD.md) | Universal engineering quality standard |
| [`docs/project-profile.md`](docs/project-profile.md) | Project-specific facts and safeguards |
| [`docs/architecture.md`](docs/architecture.md) | Verified architecture |
| [`docs/current-state.md`](docs/current-state.md) | Feature/functionality inventory |
| [`docs/interfaces-and-contracts.md`](docs/interfaces-and-contracts.md) | APIs, schemas, technical contracts |
| [`docs/known-issues.md`](docs/known-issues.md) | Defects, gaps, limitations |
| [`docs/constraints.md`](docs/constraints.md) | Invariants and change boundaries |
| [`docs/TESTING_STRATEGY.md`](docs/TESTING_STRATEGY.md) | Risk-based test-selection policy |
| [`docs/testing.md`](docs/testing.md) | Actual test commands and inventory |
| [`docs/context.md`](docs/context.md) | Durable project memory |
| [`docs/session.md`](docs/session.md) | Current work and handover |
| [`docs/pr-governance.md`](docs/pr-governance.md) | Independent review and merge controls |
| [`docs/wiki-governance.md`](docs/wiki-governance.md) | Knowledge-base governance |
| [`docs/discovery_tables.sql`](docs/discovery_tables.sql) | Supabase DDL — **run by the repo owner only** |

Operating principles (from the governance pack): evidence before assumptions;
inspect before changing; preserve working behaviour and explicit safety
controls; make the smallest change that meets the requirement; select tests
per `docs/TESTING_STRATEGY.md` and run them per `docs/testing.md`; keep one
authoritative owner per documentation topic; require review for pull
requests; never merge or deploy without explicit human authorisation.

## How it works

Four plain functions chained in `main.py` — any trigger (manual CLI today, a
cron or workflow tool later) calls `run_pipeline()` without touching the core:

```python
def run_pipeline():
    raw_data = stage1_discover_trends()
    scored_data = stage2_score_and_dedupe(raw_data)
    enriched_data = stage3_find_suppliers(scored_data)
    stage4_write_to_review_sheet(enriched_data)
```

Future scheduling is a one-liner, not a rewrite:

```cron
0 6 * * *  cd /path/to/Dropship-OS && .venv/bin/python main.py
```

All API calls are made directly from Python (`apify-client`, `gspread`,
`requests`) — Apify scrapers, reverse image search, supplier lookups, Sheets
writes, Shopify/AutoDS/DSers imports. No middleware in between.

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env        # fill in credentials
```

With **no `APIFY_TOKEN`** the pipeline runs in **demo mode** on a deterministic
seed catalog (repeated runs evolve like a live feed). Live mode never mixes
synthetic rows into the feed.

## Stage 1 — Discovery

Direct Apify actor calls (override any actor via `APIFY_*_ACTOR` env vars):

| Source | Frequency | Actor |
|---|---|---|
| TikTok Shop / Creative Center | daily | `clockworks~tiktok-scraper` |
| Instagram + Facebook Ads (Minea/AdSpy-compatible) | weekly | `apify~facebook-ads-scraper` |
| Pinterest Trends | weekly | `memo23~pinterest-search-scraper` |
| Google Trends (related queries & topics) | weekly | `axiomworks~google-trends-scraper` |
| Reddit niche subreddits | weekly | `apify~reddit-scraper` |

These IDs are the schema-verified registry in `trendscout/config.py`;
retired actor IDs must never be reused (listed in `docs/context.md`).

TikTok also fetches the configured hashtag feed (`TIKTOK_HASHTAGS`, default
`tiktokmademebuyit,tiktokshopfinds,amazonfinds,viralproducts,homegadgets`)
alongside the text query; each tag's `resultsPerPage` stays inside the 1–20
limit clamp. Estimated charge per run is shown in the Discovery test's status
table (clockworks pricing: tiered $1.00–$3.70 / 1,000 results).

Every raw row carries `product_name` (raw caption preserved as `raw_caption`,
cleaned `display_name` shown on cards), `source_platform`, `content_url`,
`engagement_metrics` (incl. saves where the actor reports them),
`thumbnail_image_url`, `date_scraped`, and `post_age_days`/`date_posted` when
the actor provides the verified `createTime`/`createTimeISO` fields —
`content_url` is the clickable proof of demand (the original TikTok/Reel/ad/
Reddit link) and travels with the row to the review sheet.

## Stage 2 — Dedupe & scoring

- **Dedupe**: perceptual thumbnail hash (DCT pHash, Hamming ≤ 12) + fuzzy
  product-name matching (0.55·Jaccard + 0.45·Levenshtein, merge ≥ 0.72),
  union-find clustering; clean product titles win as representative names.
- **Score** (spec formula):
  `engagement_growth_rate × 0.4 + cross_platform_mentions × 0.3 + google_trends_momentum × 0.3`
  with first-seen growth baselines, 90th-percentile growth normalization, and
  word-boundary trend-keyword matching. Top **20**/week above threshold.

## Stage 3 — Auto-sourcing

Reverse image search on **wholesale/dropship marketplaces ONLY**
(`aliexpress.com`, `cjdropshipping.com`, `spocket.co`, `zendrop.com`,
`1688.com`, `alibaba.com`), via the AliExpress reverse-image Apify actor plus
CJ/Spocket/Zendrop REST adapters. **Retailers** (amazon, walmart, target, …)
and **influencer/creator storefronts** (myshopify, shopify, stan.store,
beacons.ai, gumroad, linktr.ee, poshmark, depop) are rejected.

Domain matching is **boundary-safe** (deny wins; `m.aliexpress.com` passes,
`evilaliexpress.com` and `aliexpress.com.evil.com` do not) and fails closed on
unparseable URLs. Each match captures `supplier_name, supplier_url, price,
MOQ, shipping_time, rating, sold_count`; the **top 3** are ranked by
**`rating × sold_count / price`**.

Ranking is honest and currency-fair: prices are **normalized to USD** with
free keyless FX rates before ranking; a non-USD price with no known rate ranks
**last** (like an unpriced listing) — raw numbers are never compared across
currencies and no rate is ever invented; missing ratings/sold counts rank
last too — never fabricated. Demo suppliers appear in demo mode only; live
mode with empty results stays empty and retries next run.

## Stage 4 — Review sheet (the review dashboard)

**Storage tiers (priority order): Supabase → Google Sheets → CSV.** With
`SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY` set, the review table lives in
Supabase Postgres (durable across sessions, redeploys and cold starts) and the
dashboard auto-recovers rows after any instance wipe (DDL:
`docs/discovery_tables.sql`, run by the repo owner). Google Sheets
(`GOOGLE_SHEET_ID` + service account; worksheet `Review_Queue`) is an optional
export tier; local fallback `data/review_queue.csv` with the same columns is
for `--dry-run` / no-credentials runs. One row per candidate:

- clickable `content_url` + `proof_links` (proof of demand in context),
- score + sub-scores, platforms,
- `supplier_1..3_{name,link,price,currency,price_usd,moq,shipping,rating,sold}`,
- **`Approve/Reject`** column — set `Approved` or `Rejected` by hand.

Re-running the pipeline upserts rows in place and **never resets your
decisions** or import records. **Import on approve**
(`python main.py sync-approvals`): rows marked `Approved` become **draft**
products (title, images, description, supplier link, keystone retail on the
USD cost) via Shopify Admin API → AutoDS webhook → DSers webhook → demo
record, written to `Import_Status`.

## Deploy to Vercel (mobile monitoring)

The repo deploys as a Python serverless app (`vercel.json`, `api/*.py`). The
dashboard is **server-rendered behind a password**: nothing — no data, no
"Run Research" button — is visible before signing in, and every action
endpoint re-checks the session server-side (401 without it), so an
unauthenticated visitor cannot consume Apify/Shopify credits.

Project settings (Settings → General): **Framework Preset** = `Vite` (the
`nextjs` label forces `next build`), **Install Command** =
`python3 -m pip install -r requirements.txt --break-system-packages`,
**Build Command** = `echo build-skip`, **Output Directory** = `public`. The
`api/*.py` files build automatically as Python serverless functions.

1. Vercel → Project **trendscout** → Settings → **Environment Variables** →
   add the variables below (Production + Preview) and **Save**. Values are
   entered only in the Vercel dashboard — never in chat or in code.
2. **`APP_PASSWORD` is required** — until set, the deployment serves a
   "setup required" page and refuses to run (fail-closed).
3. After adding variables, **Redeploy** (Deployments → latest → ⋯ → Redeploy)
   — env vars take effect on the next deployment only.
4. Open `https://trendscout-axionis.vercel.app` on your phone → enter the
   password → tap **▶ Run Research**.

Secrets are read via `os.environ` in `trendscout/config.py` only; no
client-exposed prefixes (`NEXT_PUBLIC_` etc.); `.env*` is gitignored and
`.env.example` holds placeholders only.

**Login hardening:** brute-force protection is server-side — a **global**
failed-attempt counter (deliberately not per-IP, so rotating IPs/headers
cannot bypass it) locks the endpoint for `LOGIN_LOCKOUT_MINUTES` (default 15)
after `LOGIN_MAX_ATTEMPTS` (default 5) failures; each failed attempt is
delayed `LOGIN_FAIL_DELAY_S` (default 1s) first. While locked, even the
correct PIN is refused. Sessions last `SESSION_TTL_DAYS` (default 7).

**Secret-leak protection:** everything printed to function logs or returned
in API responses passes through `trendscout/redaction.py`, which replaces
every configured secret value (and webhook URL path/query fragments) with
`[redacted]` — including errors and tracebacks (locked by
`tests/test_web.py` + `tests/test_redaction.py`). Diagnostics survive;
credentials never do. **Access restriction (Hobby plan):** Vercel's own
Password Protection is Pro, so this uses an **app-level password gate**
enforced server-side; Vercel Authentication can stay on as a second wall
(set Deployment Protection → **Only Preview Deployments** if it interferes
with phone access).

**`GOOGLE_SERVICE_ACCOUNT_JSON`:** paste the key **raw JSON, exactly as
Google gives it** (whole file starting with `{`, newlines fine). A
base64-encoded copy is also accepted. **Future hardening (not yet needed):**
the lockout counter is instance-local (per-failure delay is the backstop);
move it to Vercel KV / Upstash if this ever becomes multi-user.

## Tests

```bash
.venv/bin/python -m pytest tests/ -q
```

Rule locks (domain suffix attacks, FX honesty, ranking defaults, upsert
continuity) live in `tests/test_trendscout_rules.py` and
`tests/test_trendscout_pipeline.py`. Select tests per
`docs/TESTING_STRATEGY.md`; the full inventory lives in `docs/testing.md`.

## Repository layout

```
main.py                # entry point — run_pipeline() + sync-approvals
trendscout/            # the four stages + domain/fx/dedupe/scoring rules
trend_discovery/       # standalone discovery library (example runner: run_pipeline.py)
api/                   # Vercel serverless shims over trendscout.web
tests/                 # pytest suites
docs/                  # project knowledge base + Supabase DDL (see index above)
ARENA.md               # agent entry point
CODING_STANDARD.md     # engineering quality standard
```

## What changed (course-correction)

n8n and the Next.js dashboard were removed entirely (`fbe1a4d`) — the
orchestration, the API calls, and the review flow are plain Python with the
sheet/dashboard as the review surface. The old web app is one
`git revert fbe1a4d` away if it's ever needed again.
