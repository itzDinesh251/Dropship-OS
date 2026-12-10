# Architecture

**Purpose:** Describe the architecture that exists in the repository.
**Scope:** Components, dependencies, deployment shape, integrations, and data flow.
**Last reviewed:** 2026-12-10

## 1. Overview

TrendScout is a pure-Python, on-demand dropshipping product-research pipeline
with a server-rendered web console. A CLI (`main.py`) chains four stages
(discovery → dedupe & scoring → supplier sourcing → review sheet). The same
core is exposed through a PIN-protected web console deployed as Python
serverless functions on Vercel (`api/*.py` shims over `trendscout/web.py`).
There is no always-running service, no scheduler, and no frontend framework:
HTML is rendered server-side with small vanilla-JS helpers.

## 2. Technology stack

| Layer / concern | Technology and version | Evidence | Status |
|---|---|---|---|
| Frontend / client | Server-rendered HTML + vanilla JS (no framework) | `trendscout/web.py` (`_STYLE`, `_SCRIPT`, `dashboard_html`) | Verified |
| Backend / services | Python 3 (3.11+), stdlib + `apify-client`, `gspread`, `requests` | `requirements.txt`, `trendscout/` | Verified |
| Data / persistence | Supabase PostgREST → Google Sheets → CSV (tiered) | `trendscout/supabase_store.py`, `trendscout/sheets.py`, `trendscout/discovery_store.py` | Verified |
| Infrastructure / deployment | Vercel Python serverless (`api/*.py`, `vercel.json`) | `api/`, `vercel.json`, `README.md` | Verified |
| Build / tooling | venv + pip; pytest; no linter/CI config in repo | `tests/`, `README.md` | Verified |

## 3. Components and responsibilities

| Component | Responsibility | Main paths | Dependencies | Verification |
|---|---|---|---|---|
| `main.py` | CLI entry: `run_pipeline()`, `sync-approvals` | `main.py` | stages 1–4 | Verified (tests + user runs) |
| `trendscout/stage1_discover.py` | Source registry (5 sources), Apify actor calls, row normalization, mock fixture mode | `trendscout/stage1_discover.py` | `apify.py`, `discovery_mock_data.json` | Verified (mock + unit tests) |
| `trendscout/stage2_score.py` | Dedupe + scoring orchestration | `trendscout/stage2_score.py` | `dedupe.py`, `scoring.py`, `imagehash.py` | Verified (tests) |
| `trendscout/stage3_source.py` | Supplier sourcing orchestration | `trendscout/stage3_source.py` | `suppliers.py`, `domain.py`, `fx.py` | Verified (tests) |
| `trendscout/stage4_review.py` | Review-store writes, approvals sync | `trendscout/stage4_review.py` | `sheets.py`, `supabase_store.py`, `importing.py` | Verified (tests) |
| `trendscout/pipeline.py` | Pipeline chaining, discovery-test path, run persistence | `trendscout/pipeline.py` | stages, `discovery_store.py` | Verified (tests) |
| `trendscout/web.py` | Request dispatcher, PIN auth + lockout, dashboard views, HTML/JS | `trendscout/web.py` | all of the above, `redaction.py` | Verified (tests + deployed UI) |
| `trendscout/apify.py` | Apify SDK call shim (signature introspection), per-run spend cap | `trendscout/apify.py` | `apify-client` | Verified (tests) |
| `trendscout/redaction.py` | Secret scrubbing for logs/responses | `trendscout/redaction.py` | `config.py` | Verified (tests) |
| `trendscout/config.py` | Env-var configuration (the only `os.environ` reader) | `trendscout/config.py` | — | Verified |
| `api/*.py` | Vercel route shims: page, login, logout, run, sync, state, decide, disc_test | `api/` | `trendscout/web.py` | Verified (deployed) |

## 4. Data flow and execution

1. **CLI run** (`python main.py`): `stage1_discover_trends()` → `stage2_score_and_dedupe()` → `stage3_find_suppliers()` → `stage4_write_to_review_sheet()`. Demo mode without `APIFY_TOKEN`; mock mode via `USE_MOCK_DISCOVERY` or forced.
2. **Web run** (`▶ Run Research`): browser → `POST /api/run` → `api/run.py` → `web.handle()` → same pipeline → rows persisted (`web_state.json` / recovered from store) → dashboard re-render.
3. **Discovery-only test** (`POST /api/disc_test`): stages 1+2 only, `limit` 1–20 items/source, optional `mock=1`; every run persists run + candidates to the discovery store (Supabase or `discovery_store.json`).
4. **Approvals**: review rows carry `Approve/Reject`; `POST /api/decide` updates state instantly + mirrors to the Sheet; `sync-approvals` imports `Approved` rows as drafts (Shopify → AutoDS → DSers → demo fallback).
5. **Session**: signed-cookie auth (`APP_PASSWORD`), server-side global brute-force lockout; all output passes `redaction.py`.

## 5. External integrations

| Integration | Purpose | Direction / protocol | Authentication category | Failure behaviour | Status |
|---|---|---|---|---|---|
| Apify (5+ actors) | Trend discovery scraping | outbound REST via `apify-client` | API token (server-side env) | per-source status rows; run continues | Verified (schemas fetched; live runs user-triggered) |
| Supabase PostgREST | Discovery runs/candidates + review store | outbound HTTPS REST | service-role key (server-side env) | falls back to JSON/CSV | Verified (tests + user infra) |
| Google Sheets (optional) | Review export + decision mirror | outbound HTTPS (`gspread`) | service-account JSON (env) | non-fatal mirror errors | Verified (tests) |
| Shopify Admin API | Draft-product import | outbound HTTPS | admin token category | fallback chain | Implemented; live use owner-triggered |
| AutoDS / DSers webhooks | Import | outbound HTTPS POST | webhook URL (env, redacted in logs) | fallback chain | Implemented; live use owner-triggered |
| FX rates (open.er-api.com / frankfurter.app) | USD normalization | outbound HTTPS GET | keyless | unknown currency ranks last | Verified (tests) |

## 6. Architecture diagram

```mermaid
flowchart LR
    CLI["main.py"] --> P["pipeline.run_pipeline"]
    WEB["Browser (PIN)"] --> API["api/*.py shims"] --> P
    P --> S1["stage1_discover (Apify / mock / demo)"]
    S1 --> S2["stage2_score (dedupe + scoring)"]
    S2 --> S3["stage3_source (wholesale suppliers + FX)"]
    S3 --> S4["stage4_review"]
    S4 --> STORE["Supabase / Sheets / CSV"]
    P --> STORE
```

## 7. Decisions and constraints

See `docs/context.md` (durable decisions) and `docs/constraints.md`
(invariants). Key shape decisions: tiered storage without new infra;
server-rendered console (no SPA); test path persists runs but never touches
supplier/review stores.

## 8. Unknowns and investigation

- Vercel Python runtime minor version not pinned in-repo (build image default) — Not verified.
- Shopify/AutoDS/DSers import paths exercised only via mocked tests — live behaviour Not verified.

## Maintenance

Update this file when architecture, component responsibilities, dependencies, data flow, or deployment structure changes. API and schema details belong in `interfaces-and-contracts.md`.
