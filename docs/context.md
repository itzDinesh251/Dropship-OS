# Durable Project Context

**Purpose:** Preserve concise, durable knowledge that future sessions need.
**Scope:** Project purpose, confirmed decisions, rationale, and important discoveries.
**Last reviewed:** 2026-12-10

## 1. Project purpose

TrendScout: automated dropshipping product-research pipeline (pure Python) —
discovery → dedupe & scoring → supplier sourcing → review sheet/dashboard,
deployed on Vercel behind an app PIN. See `docs/project-profile.md`.

## 2. Durable decisions

| Date | Decision | Rationale | Status / source |
|---|---|---|---|
| 2026-12-07 | Supplier links are URL strings only — no storage infra (B2c) | no new infrastructure without asking | Confirmed |
| 2026-12-07 | Storage tiers: Supabase primary → Google Sheets → CSV | durability across cold starts; Sheets optional tier 2 | Confirmed; `docs/discovery_tables.sql` is user-run DDL |
| 2026-12-07 | App-level PIN + server-side global brute-force lockout (not per-IP) | Hobby plan; per-IP is bypassable via header/IP rotation | Confirmed |
| 2026-12-07 | All secret values live only in Vercel/Supabase dashboards; redaction.py scrubs logs/responses | leak-audit rule, test-locked | Confirmed |
| 2026-12-08 | Zero-cost dev: mock fixture (`USE_MOCK_DISCOVERY` env or "Load Mock Data") + `MAX_SPEND_PER_RUN_USD=0.5` | stop credit burn; dev/testing at $0 | Confirmed (`010f039`) |
| 2026-12-08 | Every run persists run + candidates (test path included) | run history must be browsable | Supersedes earlier test-path rule |
| 2026-12-10 | Saved-run report is reconstructed from saved rows; exact `status_rows` persistence deferred | Supabase schema change would need user-run SQL | Confirmed |
| 2026-12-10 | Console = four server-side views (`?view=`), all sections always in DOM (one visible) | per-section pages without removing features | Confirmed (`b3bd0de`) |
| 2026-12-10 | Documentation entry chain: `ARENA.md` → `README.md` (hub) → `CODING_STANDARD.md` + `docs/` | README merge; pack's `AGENTS.md` never provided | Confirmed (`bd2c213`) |

## 3. Important discoveries

- **Apify actor schemas drift** — always fetch the CURRENT input/output schema
  before field mapping; bogus fields are silently ignored (caused a 283-row
  balloon). Prompt-supplied field names are not authoritative.
- **Dead actor IDs** (never reuse): `clockwork~tiktok-shop-scraper`,
  `apify~pinterest-scraper`, `epctex~google-trends-scraper`,
  `trudax~reddit-scraper`; `apify~facebook-ads-scraper` without `startUrls`.
- **Vercel "Redeploy" trap** — redeploys inherit stale env; only NEW builds
  pick up env changes. The deployment's served truth is `gitSource.sha`.
- **Heredoc `\"` trap** — python heredoc patches consume `\"` to `"`; write
  backslash-free generated code or anchored line-walk edits.
- **Instance-local `/tmp` state dies** across cold starts; dashboard recovers
  rows from Supabase/Sheet/CSV automatically.

## 4. Agreed development principles

- Smallest additive fix; no redesign, no DB-architecture change, no SQL by the
  agent, no LLM features, no new dependencies without asking.
- Verify acceptance criteria against the deployment's actual served commit and
  show evidence; end-to-end checks against the user's real infra when possible.
- "Don't settle for documented limitations when a better solution exists."

## 5. Rejected options

| Option | Reason rejected | Reconsider if |
|---|---|---|
| Per-IP login lockout | bypassable via IP/header rotation | never for this threat model |
| Client-exposed secret prefixes (`NEXT_PUBLIC_` etc.) | secrets must stay server-side | never |
| Agent-executed SQL / migrations | user owns all DB changes | never |
| Apify runs from the sandbox | cost + user owns live runs | never |
| Shared lockout store (KV/Upstash) | over-engineering for single-user | app becomes multi-user/public |

## 6. Open strategic questions

- Adopt the pack's `AGENTS.md` (and `CLAUDE.md`/`CODEX.md`) as extra entry
  points, or stay README-canonical? — owner: user.
- Persist exact per-source `status_rows` for saved runs (needs user-run
  `ALTER TABLE`)? — owner: user; currently reconstructed reports suffice.

## Maintenance rules

- Store durable knowledge, not a chronological conversation transcript.
- Do not duplicate architecture, interface specifications, issue registers,
  test procedures, or current session details.
- Update only when a confirmed durable decision or discovery changes.
- Mark uncertain items explicitly; remove stale items when superseded and
  retain the decision history only when useful.
