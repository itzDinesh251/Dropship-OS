# Current Functional State

**Purpose:** Inventory significant capabilities and their evidenced implementation status.
**Scope:** What the project currently does, not what it is intended to do.
**Last reviewed:** 2026-12-10 (ticket #19 Discovery quality Phase 1 tip; 189 tests passing)

## Status definitions

- **Working and verified:** Relevant behaviour was executed and evidence recorded.
- **Implemented, not verified:** Implementation exists but has not been adequately exercised.
- **Partially implemented:** Some required behaviour exists; material gaps remain.
- **Incomplete:** Work has started but the capability is not complete.
- **Not implemented:** No implementation was found after an appropriate inspection.
- **Broken / blocked:** Evidence shows the capability fails or cannot currently be used.
- **Unknown:** Insufficient inspection or evidence to classify it.

## Functional inventory

| Capability | What it does | Status | Relevant paths | Evidence / verification | Limitations |
|---|---|---|---|---|---|
| CLI pipeline (4 stages) | discovery → score → source → review | Working and verified | `main.py`, `trendscout/pipeline.py` | pytest suites; owner-run demos | Live scrapes cost Apify credits |
| Demo mode | Deterministic seed catalog without `APIFY_TOKEN` | Working and verified | `trendscout/demo_data.py` | tests; repeated runs evolve | Synthetic rows never mix into live feeds |
| Mock discovery mode | $0 test data from `discovery_mock_data.json` | Working and verified | `trendscout/stage1_discover.py` | tests (`USE_MOCK_DISCOVERY`, `mock=1`) | Fixture is 12 rows (6 kept + 6 structured rejects) |
| Discovery quality Phase 1 (#19) | A1 trend-unavailable renorm; A2 caption cleaning (display only, `no_product_text` reject); A3 hashtag-proof clustering; A4 post-age (`createTime`/`createTimeISO`, `stale_post`); A5 multi-hashtag TikTok input + per-tag clamp + est. charge; B1–B3 display | Working and verified | `caption.py`, `stage1_discover.py`, `scoring.py`, `dedupe.py`, `web.py` | 23 new rule-locked tests; golden canonical keys; e2e render check | No live-Apify verification yet (owner-triggered); hashtag fairness in kept set deferred to Phase 2 |
| Discovery-only test path | Stages 1+2, 1–20 items/source, MOCK/LIVE/DEMO chip; measurements (views/age p50+p90, samples, est. charge), product-cue badges, save/share rates, cleaned captions | Working and verified | `trendscout/web.py`, `trendscout/pipeline.py` | tests; e2e render check; deployed Preview use | Persists run+candidates only (measurements saved in `sources` blob) |
| Per-run spend cap | `MAX_SPEND_PER_RUN_USD=0.5` → `max_total_charge_usd` | Working and verified | `trendscout/apify.py` | tests | Per-run, not per-month |
| Dedupe & scoring | pHash + fuzzy-name dedupe; 40/30/30 score with breakdown; clustering ignores generic hashtags (A3); trend-signal-unavailable renorm (A1) | Working and verified | `dedupe.py`, `caption.py`, `scoring.py`, `imagehash.py` | rule-locked tests incl. golden canonical keys | Velocity mixes post-age (known timestamps) and first_seen fallback |
| Supplier sourcing | Wholesale-only reverse-image sourcing, top-3 ranked | Working and verified | `stage3_source.py`, `suppliers.py`, `domain.py`, `fx.py` | rule-locked tests (domain boundary, FX honesty) | Live adapters owner-triggered |
| Review store (tiered) | Supabase → Sheets → CSV; upsert preserves decisions | Working and verified | `supabase_store.py`, `sheets.py` | tests incl. recovery-after-wipe | v2 SQL ON HOLD |
| Approvals + import | `Approved` rows → draft products via Shopify/AutoDS/DSers | Working and verified (mocked); live import Implemented, not verified | `importing.py`, `stage4_review.py` | tests with mocked endpoints | Real imports owner-triggered |
| Web console — auth | PIN login, signed cookies, global brute-force lockout | Working and verified | `trendscout/web.py` | tests (lockout, forged cookie) | Instance-local counter (see known-issues) |
| Web console — views | Home / Research / Activity / Integrations & config / Approvals | Working and verified | `trendscout/web.py` | tests + deployed Preview | — |
| Results browser | Source tabs (All first), 3/row cards kept + rejected (badges + reasons), date groups (earlier collapsed), per-run sub-groups, Report status tab (tables only) | Working and verified | `trendscout/web.py` | tests + jsdom e2e + deployed Preview | Saved-run report raw counts reconstructed (KI-004) |
| Run history | Per-run dropdown filter | Working and verified | `trendscout/web.py` | tests | — |
| Last-run continuity | sessionStorage restore of panel+grid across page navigation; server-rendered content always wins | Working and verified | `trendscout/web.py` `restoreLastRun` | node harness + jsdom e2e (NAV RESTORE OK) | per-tab; cross-device durability needs Supabase tier |
| Secret redaction | Logs/responses scrubbed via `redaction.py` | Working and verified | `trendscout/redaction.py` | test-locked | — |
| Home page + premium UI | Sticky topbar, hero, feature cards, responsive grid | Working and verified | `trendscout/web.py` | deployed Preview; render smoke-check | Browser E2E owner-verified |

## Important workflows

1. **Run Research** → `POST /api/run` → pipeline → rows persisted → dashboard refresh. Failure: `_safe_500` with redacted error. Verified via tests; live run owner-triggered.
2. **Load Mock Data / Discovery test** → `POST /api/disc_test` (mock=1) → normalized candidates + status rows → run+candidates persisted → panel + saved grid. Verified via tests + Preview.
3. **Approve** → `POST /api/decide` → instant state update + Sheet mirror → `sync-approvals` import chain. Verified mocked.

## Coverage gaps

- Features with no tests: none known at capability level; live-network paths mocked by policy.
- Features implemented but not exercised: real Shopify/AutoDS/DSers imports; live FB/Reddit actor runs (owner-triggered).
- Environment-dependent capabilities: Supabase-backed store (tests use fakes/JSON); Vercel cold-start behaviour.
- Capabilities requiring external credentials or services: Apify, Supabase, Google Sheets, Shopify/webhooks.

## Maintenance

Update status only when new evidence supports the change. Detailed defect records belong in `docs/known-issues.md`; architecture belongs in `docs/architecture.md`.
