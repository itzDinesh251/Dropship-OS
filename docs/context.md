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
| 2026-12-07 | App-level PIN + server-side global brute-force lockout (not per-IP) | Hobby plan; per-IP is bypassable | Confirmed |
| 2026-12-07 | All secret values live only in dashboards/env; `redaction.py` scrubs logs/responses | leak-audit rule, test-locked | Confirmed |
| 2026-12-08 | Zero-cost dev: mock fixture + `MAX_SPEND_PER_RUN_USD=0.5` | stop credit burn | Confirmed (`010f039`) |
| 2026-12-08 | Every run persists run + candidates (test path included) | run history must be browsable | Supersedes earlier test-path rule |
| 2026-12-10 | Saved-run report reconstructed from saved rows; `status_rows` persistence deferred | needs user-run SQL | Confirmed |
| 2026-12-10 | Console = server-side views (`?view=`), all sections always in DOM (one visible) | per-section pages without removing features | Confirmed (`b3bd0de`) |
| 2026-12-10 | Documentation entry chain: `ARENA.md` → `README.md` (hub) → `CODING_STANDARD.md` + `docs/` | README merge; pack's `AGENTS.md` never provided | Confirmed (`bd2c213`) |
| 2026-12-10 | **Documentation discipline: behavior-changing commits update `docs/session.md` in the same commit; `docs/context.md` on durable changes** | a ritual-only record goes stale within one milestone (observed) | Confirmed |
| 2026-12-10 | Premium dark UI + Home landing as default view; JS must contain zero HTML entities | entities in `<script>` broke every button (KI-008) | Confirmed (`526307c`, test-locked) |

## 3. Important discoveries

- **Browser-only JS breakage slips past pytest** (twice: entities-in-script, missing `pick()`) — vanilla JS is now behaviour-locked by `tests/test_js_behavior.py`, which runs the real `_SCRIPT` in node against a fake DOM; run it whenever `_SCRIPT` changes.
- **HTML entities inside `<script>` are never decoded** — they cause parse errors that kill the entire script block. Entities belong in HTML attributes only (test-locked in `test_discovery_test.py`).
- **Apify actor schemas drift** — fetch the CURRENT schema before field mapping; bogus fields are silently ignored (283-row balloon).
- **Dead actor IDs** (never reuse): `clockwork~tiktok-shop-scraper`, `apify~pinterest-scraper`, `epctex~google-trends-scraper`, `trudax~reddit-scraper`; `apify~facebook-ads-scraper` without `startUrls`.
- **Vercel "Redeploy" trap** — redeploys inherit stale env; only NEW builds pick up changes; served truth = `gitSource.sha`.
- **Heredoc `\"` trap** — python heredoc patches consume `\"` to `"`; write backslash-free generated code or anchored line-walk edits.
- **Instance-local `/tmp` state dies** across cold starts; dashboard recovers rows from Supabase/Sheet/CSV.

## 4. Agreed development principles

- Smallest additive fix; no redesign (except explicit owner requests), no DB-architecture change, no SQL by the agent, no LLM features, no new dependencies without asking.
- Verify acceptance criteria against the deployment's actual served commit and show evidence.
- "Don't settle for documented limitations when a better solution exists."
- Evidence before assumptions: fill docs from the repository (tests, code, git), mark unknowns explicitly.

## 5. Rejected options

| Option | Reason rejected | Reconsider if |
|---|---|---|
| Per-IP login lockout | bypassable via IP/header rotation | never for this threat model |
| Client-exposed secret prefixes | secrets must stay server-side | never |
| Agent-executed SQL / migrations | user owns all DB changes | never |
| Apify runs from the sandbox | cost + user owns live runs | never |
| Shared lockout store (KV/Upstash) | over-engineering for single-user | app becomes multi-user/public |
| Ritual-only doc updates | records went stale within one milestone | never — per-commit discipline adopted |

## 6. Open strategic questions

- Adopt the pack's `AGENTS.md` (and `CLAUDE.md`/`CODEX.md`) as extra entry points, or stay README-canonical? — owner: user.
- Persist exact per-source `status_rows` for saved runs (needs owner-run `ALTER TABLE`)? — owner: user; reconstructed reports suffice meanwhile.

## Maintenance rules

- Store durable knowledge, not a chronological conversation transcript.
- Do not duplicate architecture, interface specifications, issue registers, test procedures, or current session details.
- Update only when a confirmed durable decision or discovery changes.
- Mark uncertain items explicitly; remove stale items when superseded and retain the decision history only when useful.
