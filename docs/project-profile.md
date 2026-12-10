# Project Profile

**Purpose:** Record verified project identity, domain-specific operating context, and safeguards.
**Scope:** Project-specific facts that should not be assumed to apply to other repositories.
**Last reviewed:** 2026-12-10

## 1. Project identity

- Project name: TrendScout (repository: Dropship-OS)
- Repository: https://github.com/itzDinesh251/Dropship-OS (private)
- Product or service purpose: Automated dropshipping product-research pipeline — discover trending products, score them, auto-source wholesale suppliers, and route them through a human review queue with optional draft-product import.
- Primary users / stakeholders: The repository owner (personal research tool; mobile monitoring via Vercel). Verified from deployment attribution and review workflow.
- Business or operational criticality: Personal tooling; low blast radius. Monetary sensitivity is real but small (Apify credit spend).
- Environments: local (venv + `.env`), Vercel Preview (feature branch) and Production (main).
- Primary maintainers / owner: Repository owner (GitHub `itzDinesh251`); AI agent sessions assist under the constraints below.

## 2. Technology and operating environment

- Languages and frameworks: Python 3 (3.11+); no web framework — server-rendered HTML + vanilla JS. See `architecture.md`.
- Runtime and supported versions: CPython 3.11+ (Vercel Python runtime). Not version-pinned in repo.
- Build and package tools: venv + pip (`requirements.txt`); pytest.
- Data stores: Supabase Postgres (primary), Google Sheets (optional tier), CSV/JSON files (fallback).
- External services and integrations: Apify actors, Supabase PostgREST, Google Sheets, Shopify Admin API, AutoDS/DSers webhooks, keyless FX rate APIs.
- Deployment platform: Vercel serverless (project `trendscout`, team `Axionis`).
- Required credentials or permissions (categories only): `APP_PASSWORD`, `APIFY_TOKEN`, `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY`, Google service-account JSON + `GOOGLE_SHEET_ID`, Shopify/AutoDS/DSers webhook or API credentials. Values live only in Vercel/Supabase dashboards and local `.env` (gitignored).

## 3. Domain-specific safeguards

- **Paid resources (Apify credit spend)**
  - Protected asset: owner's Apify budget.
  - Allowed without approval: mock/demo runs ($0); tests with mocked actors.
  - Requires explicit approval: any live actor run with real spend (owner initiates from the Preview UI).
  - Prohibited: agent-initiated live Apify calls from the sandbox.
  - Validation: `MAX_SPEND_PER_RUN_USD=0.5` enforced in `trendscout/apify.py`.
  - Authorising role: owner.
- **External communications / purchases (imports)**
  - Protected asset: owner's Shopify store, AutoDS/DSers accounts.
  - Allowed without approval: mocked import tests.
  - Requires explicit approval: real draft-product creation (owner marks rows `Approved`).
  - Prohibited: agent-initiated live imports.
  - Audit trail: `Import_Status` column per row.
  - Authorising role: owner.
- **Destructive data operations**
  - Protected asset: review decisions.
  - Invariant: re-runs upsert in place and must never reset `Approve/Reject` decisions (test-locked).
  - Prohibited: agent-executed SQL/migrations (owner runs DDL from `docs/discovery_tables.sql`).
  - Authorising role: owner.
- **Autonomous agents and delegated authority**
  - Agent may: read/inspect, edit source+tests within task scope, push to the existing feature branch (Preview-only grant).
  - Agent must ask before: any commit/push outside the grant, merges, Production deploys, dependency additions.
  - Prohibited: changing env vars, reading/revealing secret values, running SQL, live external spend.

## 4. Environment and access boundaries

- Production access policy: owner-only; Vercel dashboard + Supabase dashboard.
- External service access policy: server-side env vars only; no client-exposed prefixes.
- Paid-resource usage policy: per-run cap $0.5; live runs owner-triggered.
- Data export / sharing restrictions: none stated beyond secret handling.
- Secrets management approach: values in Vercel/Supabase dashboards or local `.env`; `trendscout/config.py` reads them; `redaction.py` scrubs all outputs. Verified (test-locked).
- Backup and recovery expectations: Supabase is durable; dashboard recovers rows after instance wipes; Sheet is an optional mirror.

## 5. Project-specific change constraints

- Architecture that must be preserved: `architecture.md` (four-stage pipeline; server-rendered console).
- Interfaces requiring compatibility: `interfaces-and-contracts.md` (web.handle routes; store interfaces; review-row columns).
- Dependencies requiring approval before change: any new package/framework/infrastructure (owner asked to be consulted first).
- Migration requirements: SQL DDL is owner-run (`docs/discovery_tables.sql`).
- Release and deployment approvals: merges and Production deploys require explicit owner authorisation; Preview pushes are pre-granted on the feature branch.

## 6. Evidence and open questions

| Item | Status (Verified / Not verified / Unknown) | Evidence or owner |
|---|---|---|
| Project purpose | Verified | README, `main.py`, pipeline tests |
| Technology stack | Verified | `requirements.txt`, `trendscout/`, `api/` |
| Environments | Verified | Vercel deploys + local runs |
| Critical safeguards | Verified | tests (decisions preserved, redaction, spend cap) + owner rules |
| Production boundaries | Verified | constraints in this profile + `docs/constraints.md` |
| Release authority | Verified | git etiquette grant (owner stated) |

## Maintenance

Update this profile when durable project-level boundaries, domain safeguards, ownership, or environments change. Detailed implementation belongs in the other authoritative documentation files.
