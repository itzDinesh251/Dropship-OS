# Interfaces and Technical Contracts

**Purpose:** Define the actual interfaces on which components and external consumers depend.
**Scope:** APIs, schemas, events, function/module boundaries, data formats, and compatibility expectations.
**Last reviewed:** 2026-12-10

## 1. Interface inventory

| Interface | Provider | Consumer | Location | Contract source | Status |
|---|---|---|---|---|---|
| HTTP console + JSON API | `trendscout/web.py` `handle()` | Browser, `api/*.py` shims | `trendscout/web.py`, `api/` | code + `tests/test_web.py` | Verified |
| Discovery store | `discovery_store.get_store()` | `pipeline._persist_run`, web run browser | `trendscout/discovery_store.py` | code + `tests/test_storage.py` | Verified |
| Review store | `SupabaseReviewWriter` / `CsvReviewWriter` / `build_writer` | stage4, web recovery/decide | `supabase_store.py`, `sheets.py` | code + tests | Verified |
| Apify actor calls | `apify._call_actor` (introspects SDK signature) | stage1 | `trendscout/apify.py` | code + `tests/test_apify_compat.py` | Verified |
| Candidate row schema | stage1 `_normalize_row_ex` | stages 2–4, stores, web | `trendscout/stage1_discover.py` | code + tests | Verified |

## 2. HTTP / RPC APIs

All routes are dispatched by `web.handle(method, route, headers, body=b"", *, secret, runner, syncer, state_reader, data_dir, sheet_decider, disc_runner) -> (status, headers_dict, body_str)`. `api/*.py` files are one-route shims (page, login, logout, run, sync, state, decide, disc_test).

- **`GET page`** — dashboard HTML (auth-gated; login page otherwise). Query `?view=home|research|activity|integrations|approvals` selects the visible view (all views always rendered).
- **`POST login`** — form `password`; sets signed cookie; global brute-force lockout (`LOGIN_MAX_ATTEMPTS` / `LOGIN_LOCKOUT_MINUTES` / `LOGIN_FAIL_DELAY_S`).
- **`POST logout`** — clears cookie.
- **`POST run`** — full pipeline; JSON `{ok, count, rows}`. Runs mock/demo/live per env.
- **`POST disc_test`** — form `limit` (1–20), `mock` (0/1); JSON `{ok, count, mode, limit, sources, panel_html, candidates, grid_html}` (`grid_html` = full saved-grid HTML for in-place refresh).
- **`POST decide`** — form `key`, `decision` ∈ {approved, rejected, pending}; JSON `{ok, key, decision, sheet}`.
- **`POST sync`** — import approved rows; JSON `{ok, imported}`.
- **`GET state`** — JSON `{rows}` (review rows for polling).
- Auth: every non-login endpoint re-checks the session server-side (401 without it). Error responses are JSON `{ok:false, error}` with secrets redacted (`redaction.py`).

## 3. Events and asynchronous contracts

None. The system is request/response only; "jobs" are synchronous request handlers (Vercel function timeout is the implicit budget).

## 4. Data and persistence contracts

- **Discovery runs** (`discovery_runs` / JSON `runs`): `id` (`run_YYYYMMDD_HHMMSS_xxxxxx`), `started_at`, `finished_at`, `status`, `total_raw_items`, `total_kept_items`, `feed_mode` (`mock|demo|live`). Owner-run DDL: `docs/discovery_tables.sql`. **Compatibility rule: the agent never adds columns without owner-run SQL.**
- **Discovery candidates** (`discovery_candidates` / JSON `candidates`): `run_id`, `source_key`, `row_status` (`kept|rejected`), `rejection_reasons[]`, `product_name`, `keyword`, `score_total`, `scores{engagement_growth_rate, cross_platform_mentions, google_trends_momentum, total}`, `engagement_metrics{views, likes, comments, shares, sold_count}`, `platforms[]`, `content_links[{platform,url}]`, `product_url`, `thumbnail_image_url`, `source_keys[]`, `date_scraped`. **Persistence mapping (`discovery_store.candidate_row`)**: the saved row carries the owner-run DDL columns only; structured row status (`row_status`, `rejection_reasons[]`) rides inside the `score_breakdown` jsonb as `_row_status`/`_rejection_reasons` (the DDL has no columns for it — never add columns without owner-run SQL). Renderers read top-level fields first, then the blob.
- **Review rows** (Supabase/Sheet/CSV): `product_name, source_platform, content_url, proof_links, score` + sub-scores, `platforms`, `supplier_1..3_{name,link,price,currency,price_usd,moq,shipping,rating,sold}`, `Approve/Reject`, `Import_Status`. **Invariant: upserts never reset decisions.**
- **Row contract (stage 1 output)**: every raw row carries `product_name, source_platform, content_url, engagement_metrics, thumbnail_image_url, date_scraped`.

## 5. Internal module contracts

- `pipeline.run_pipeline(cfg, writer=...)` → `(target, rows)`; `pipeline.run_discovery_test(cfg, item_limit, force_mock)` → candidate list (persists run+candidates; never touches supplier/review stores).
- `stage1_discover.SOURCES`: tuple registry `(key, full label, tab label, verified actor input)` — 5 sources (`tiktok`, `meta-ads`, `pinterest`, `trends`, `reddit`).
- `stage1_discover.LAST_SOURCE_STATUS`: per-source status rows (`label, actor, input, raw, kept, status, error, rejection_reasons, sample_keys`) — rendered in the Report status tab.
- `discovery_store.get_store()` → `DiscoveryStore` (Supabase) or `JsonDiscoveryStore`; interface: `save_run(dict)`, `save_candidates(run_id, rows)`, `load_runs(limit)`, `load_candidates(run_id=None, source_key=None, limit)`.
- `web.sign_session(secret, exp)` / `check_auth(headers, secret)` — cookie auth used by tests too.

## 6. External integrations

- **Apify actors** (categories only; tokens in env): verified input fields — TikTok `searchQueries`/`resultsPerPage`; Reddit `scrapeMode:"posts"`, `startUrls`, `maxPostsPerCommunity` (NOT `crawlComments`/`maxComments`/`maxPostCount`); Facebook `isDetailsPerAd`, `resultsLimit`; Pinterest `searchQueries`/`searchScope`/`maxItems`; Google Trends `searchTerms[]`/`outputs[]`/`maxItems`. Failures surface as per-source status rows; the run continues.
- **Supabase PostgREST**: REST over HTTPS, service-role key server-side; upsert-by-`id`.
- **FX rates**: `open.er-api.com`, `frankfurter.app` (keyless); unknown rate ⇒ rank last.

## 7. Breaking-change risks

| Contract | Consumers affected | Risk | Compatibility / migration requirement |
|---|---|---|---|
| Review-row columns | Sheets mirror, Supabase writer, web cards | High — decision loss if columns change | Additive columns only; owner-run SQL |
| `handle()` signature | all `api/*.py` shims + tests | Medium | Update shims + tests together |
| Candidate `scores` keys | web cards, Report tab, scoring tests | Medium | Keep keys additive |
| `feed_mode` values (`mock|demo|live`) | run history, report actor line | Low | Enum-like; extend carefully |
| `score_breakdown` extra keys `_row_status`/`_rejection_reasons` | saved-grid cards, Report tab | Low | additive; readers must ignore unknown keys |

## 8. Unknowns

- Live Shopify Admin API and AutoDS/DSers webhook request/response details — implemented from docs, live behaviour Not verified.
- Apify actor output beyond fetched schemas (FB `snapshot.*` sub-fields are user-observed spellings) — Not verified.

## Maintenance

Update this file whenever an interface, schema, event, persisted format, or compatibility requirement changes. Architecture belongs in `architecture.md`; issue details belong in `known-issues.md`.
