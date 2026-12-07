# TrendScout

Automated dropshipping product-research pipeline — **pure Python, on-demand**.
One command runs discovery → dedupe & scoring → supplier sourcing → the review
sheet. No n8n, no web app, no scheduler, no always-running service: you run it
when you want fresh results and review the output in a Google Sheet.

```bash
python main.py                  # run the full pipeline
python main.py --dry-run        # same, but write data/review_queue.csv locally
python main.py --demo           # force the demo catalog (no APIFY_TOKEN needed)
python main.py sync-approvals   # import rows marked "Approved" in the sheet
```

## How it works

The core is four plain functions chained in `main.py` — any trigger mechanism
(manual CLI today, a cron job or workflow tool later) calls `run_pipeline()`
without modifying the core logic:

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
`requests`) — Apify scrapers, reverse image search, supplier lookups,
Google Sheets writes, and Shopify/AutoDS/DSers imports. There is no webhook
or middleware in between.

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
| TikTok Shop / Creative Center | daily | `clockwork~tiktok-shop-scraper` |
| Instagram + Facebook Ads (Minea/AdSpy-compatible) | weekly | `apify~facebook-ads-scraper` |
| Pinterest Trends | weekly | `apify~pinterest-scraper` |
| Amazon Movers & Shakers + Google Trends | weekly | `epctex~google-trends-scraper` + `junglee~amazon-crawler` |
| Reddit niche subreddits | weekly | `trudax~reddit-scraper` |

Every raw row carries `product_name, source_platform, content_url,
engagement_metrics, thumbnail_image_url, date_scraped` — `content_url` is the
clickable proof of demand (the original TikTok/Reel/ad/Reddit link) and travels
with the row all the way to the review sheet.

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
MOQ, shipping_time, rating, sold_count` and the **top 3** are ranked by the
spec formula **`rating × sold_count / price`**.

Ranking is honest and currency-fair:

- prices are **normalized to USD** with free keyless FX rates
  (`open.er-api.com`, ECB via `frankfurter.app`) before ranking — a ¥720 quote
  and a $200 quote compare as $100 vs $200;
- a non-USD price with no known rate ranks **last** (like an unpriced listing) —
  raw numbers are never compared across currencies, and no rate is ever invented;
- missing ratings/sold counts rank last too — never fabricated.

Demo suppliers appear in demo mode only; live mode with empty results stays
empty and retries next run.

## Stage 4 — Review sheet (the review dashboard)

**Storage tiers (priority order): Supabase → Google Sheets → CSV.** With
`SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY` set, the review table lives in
Supabase Postgres (durable across sessions, redeploys and cold starts) and
the dashboard auto-recovers rows after any instance wipe. Google Sheets
(`GOOGLE_SHEET_ID` + service account; worksheet `Review_Queue`) remains an
optional export tier; locally to `data/review_queue.csv` with
the same columns (the Vercel fallback `/tmp/...` is instance-local scratch:
configure the Sheet for durable runs + decisions; the dashboard recovers
rows from the Sheet automatically after any instance wipe). The local
fallback is for `--dry-run` / no-credentials runs. One row per candidate:

- clickable `content_url` + `proof_links` (proof of demand in context),
- score + sub-scores, platforms,
- `supplier_1..3_{name,link,price,currency,price_usd,moq,shipping,rating,sold}`,
- **`Approve/Reject`** column — set `Approved` or `Rejected` by hand.

Re-running the pipeline upserts rows in place and **never resets your
decisions** or import records.

**Import on approve** (`python main.py sync-approvals`): rows marked
`Approved` are created as **draft** products (title, images, description,
supplier link, keystone retail on the USD cost) via
Shopify Admin API → AutoDS webhook → DSers webhook → demo record,
and the result is written to `Import_Status`.

## Deploy to Vercel (mobile monitoring)

The repo deploys as a Python serverless app (see `vercel.json`, `api/*.py`).
The dashboard is **server-rendered behind a password**: nothing — no data, no
"Run Research" button — is visible before signing in, and every action
endpoint re-checks the session server-side (401 without it), so an
unauthenticated visitor cannot consume Apify/Shopify credits.

Project settings that make the deploy work (Settings → General): **Framework
Preset** = `Vite` (a non-Next preset — the `nextjs` label forces `next build`),
**Install Command** = `python3 -m pip install -r requirements.txt
--break-system-packages` (build image Python is externally managed),
**Build Command** = `echo build-skip`, **Output Directory** = `public`.
The `api/*.py` files build automatically as Python serverless functions.

1. Vercel → Project **trendscout** → Settings → **Environment Variables** →
   add the variables below (Production + Preview) and **Save**. Values are
   entered only in the Vercel dashboard — never in chat or in code.
2. **`APP_PASSWORD` is required** — until it is set, the deployment serves a
   "setup required" page and refuses to run (fail-closed).
3. After adding variables, **Redeploy** (Deployments → latest → ⋯ → Redeploy)
   — env vars take effect on the next deployment only.
4. Open `https://trendscout-axionis.vercel.app` on your phone → enter the
   password → tap **▶ Run Research**.

Secrets are read via `os.environ` in `trendscout/config.py` only; there are
no client-exposed prefixes (`NEXT_PUBLIC_` etc.), and the page's small script
only calls same-origin endpoints. `.env*` is gitignored; `.env.example` holds
placeholders only.

**Login hardening:** the login endpoint is brute-force protected
server-side — a **global** failed-attempt counter (deliberately not per-IP,
so rotating IPs or headers cannot bypass it) locks the endpoint for
`LOGIN_LOCKOUT_MINUTES` (default 15) after `LOGIN_MAX_ATTEMPTS` (default 5)
failures; every failed attempt is delayed `LOGIN_FAIL_DELAY_S` (default 1s)
first. While locked, even the correct PIN is refused. Sessions last
`SESSION_TTL_DAYS` (default 7) days; adjust both in Settings → Environment
Variables or in `.env` locally.

**Secret-leak protection:** everything TrendScout prints to function logs
and returns in API responses is passed through `trendscout/redaction.py`,
which replaces every configured secret value (and URL path/query fragments
of webhook URLs) with `[redacted]` — including error messages and
tracebacks (`tests/test_web.py` + `tests/test_redaction.py` lock this).
Error diagnostics survive ("apify failed…"); credentials never do.

**Future hardening (not yet needed):** the lockout counter lives in the
function instance's filesystem, so a cold start can reset it (the always-on
per-failure delay is the backstop). If this tool ever becomes multi-user or
public-facing, move the counter to a shared store (Vercel KV / Upstash
Redis) for a truly cross-instance lockout.

**`GOOGLE_SERVICE_ACCOUNT_JSON`:** paste the key **raw JSON, exactly as
Google gives it** (the whole file contents starting with `{` — newlines are
fine, no base64 or escaping needed). A base64-encoded copy is also accepted.

**Access restriction (Hobby plan):** Vercel's *Password Protection* is a Pro
feature, so this project uses an **app-level password gate** enforced
server-side (`trendscout/web.py`, tests in `tests/test_web.py`). Vercel's own
"Vercel Authentication" (SSO) can stay enabled as a second wall; if it
interferes with phone access, set Project → Settings → Security →
Deployment Protection → **Only Preview Deployments** and rely on the app
password for production.

## Tests

```bash
.venv/bin/python -m pytest tests/ -q
```

Rule locks (domain suffix attacks, FX honesty, ranking defaults, upsert
continuity) live in `tests/test_trendscout_rules.py` and
`tests/test_trendscout_pipeline.py`. The standalone `trend_discovery/`
discovery library keeps its own tests.

## Repository layout

```
main.py                # entry point — run_pipeline() + sync-approvals
trendscout/            # the four stages + domain/fx/dedupe/scoring rules
trend_discovery/       # standalone discovery library (its example runner: run_pipeline.py)
tests/                 # pytest suites
```

## What changed (course-correction)

n8n and the Next.js dashboard were removed entirely (`fbe1a4d`) — the
orchestration, the API calls, and the review flow are now plain Python with
the Google Sheet as the single review surface. The old web app is one
`git revert fbe1a4d` away if it's ever needed again.
