# Known Issues and Technical Limitations

**Purpose:** Maintain an evidence-based register of defects, gaps, debt, and operational limitations.
**Scope:** Confirmed issues and clearly separated suspected or unverified observations.
**Last reviewed:** 2026-12-10

## Status and evidence rules

- **Confirmed:** Reproduced or directly evidenced.
- **Suspected:** Plausible, but not yet confirmed.
- **Not verified:** Evidence is insufficient.
- **Blocked:** Investigation or resolution depends on an external condition.
- **Resolved:** Fix is merged/released and the relevant verification is recorded.

Do not invent issues. Do not turn a missing test into a confirmed defect.

## Issue register

| ID | Type | Description | Evidence / affected paths | Impact | Status | Workaround | Owner |
|---|---|---|---|---|---|---|---|
| KI-001 | limitation | Login lockout counter is instance-local (`/tmp`); a cold start can reset it | `trendscout/web.py` `_load_login_state` | Lockout may reset across instances | Confirmed (accepted) | Always-on per-failure delay; move to KV/Upstash if multi-user | Owner |
| KI-002 | limitation | Vercel `/tmp` state (web_state, review CSV) is instance-local | `trendscout/web.py`, `README.md` | Views can look empty after instance wipe | Confirmed | Dashboard auto-recovers rows from Supabase/Sheet/CSV; discovery panel/grid restore from sessionStorage (KI-012) | Owner |
| KI-003 | limitation | Apify actor schemas drift; invalid input fields are silently ignored | session history (283-row balloon) | Wrong field names → wasted spend, bad rows | Confirmed | Always fetch current actor schema before mapping (process rule) | Agent + owner |
| KI-004 | gap | Exact per-source raw counts for saved runs are not persisted (`status_rows`) | `trendscout/web.py` `_saved_run_report_html` | Saved-run Report tab shows reconstructed counts | Confirmed (improved #19: per-source measurements + est. charge now persist inside `discovery_runs.sources` blob) | Report reconstruction from kept+rejected rows; live panel shows exact table | Owner (DDL if wanted) |
| KI-005 | limitation | Vercel "Redeploy" inherits stale env; only new builds pick up env changes | Vercel behaviour; README | Config changes appear "ignored" | Confirmed | New deploy after env change; verify served `gitSource.sha` | Owner |
| KI-006 | limitation | App is single-user PIN auth with no roles/multi-tenancy | `trendscout/web.py` | No per-user data separation | Confirmed (by design) | Vercel Authentication as second wall | Owner |
| KI-007 | debt | v2 review-store SQL (`replace_review_rows` UPSERT) is on hold after v1 bug | session history | Sheet mirror uses v1 path | Blocked (owner-run SQL policy) | Decisions preserved by upsert-in-place | Owner |
| KI-008 | Resolved | Buttons/tabs inert: HTML entities inside `<script>` broke JS parsing | fixed `526307c`, test-locked | Whole console non-interactive | Resolved | — | — |
| KI-009 | Resolved | Bogus actor input fields (`maxItems`, `includeMediaLinks`) ballooned Reddit rows | fixed via schema-verified `scrapeMode`/`maxPostsPerCommunity` | 283-row runs | Resolved | — | — |
| KI-010 | Resolved | Author CSS `display:*` overrode the `hidden` attribute — Report tab still showed cards | fixed `12fb718` (`[hidden]{display:none!important}`); jsdom e2e | wrong tab content visible | Resolved | — | — |
| KI-011 | Resolved | Scoring silently dropped below-threshold rows — source tabs looked empty while the report counted them | fixed `12fb718`; rejected rows retained as cards with `below_score_cutoff` badge + reason; status persisted in `score_breakdown` jsonb blob | misleading empty tabs, dishonest counts | Resolved | — | — |
| KI-012 | Resolved | Run results vanished on page navigation — per-instance `/tmp` store; a later GET could hit an instance that never saw the run | fixed `9a310ba`; `restoreLastRun()` re-applies panel+grid from sessionStorage (server-rendered content wins) | "last run" lost on Home to Research | Resolved | — | — |
| KI-013 | limitation | clockworks date filters are buggy on hashtags (measured: 3.6-year-old videos pass) | external measurement (2026-10), clockworks input schema | actor-side recency cannot be trusted | Confirmed | our-code stale filter: `MAX_POST_AGE_DAYS` (default 30) marks `stale_post` from verified `createTime`/`createTimeISO` | Agent + owner |
| KI-014 | gap | Disc-test kept rows are the actor's top-of-stream slice: with multi-hashtag input (A5), later tags may contribute little inside a small per-source slice | `trendscout/stage1_discover.py` `_source_cap` | disc-test coverage mix can skew to early targets | Confirmed (by design in Phase 1: dropdown slice guarantee is test-locked) | Run Research keeps per-target yield; Phase 2: fair slicing via verified per-row attribution (`searchHashtag`/`searchQuery`) | Owner |
| KI-015 | limitation | Fixture/older rows without timestamps get no `post_age_days`; their growth velocity falls back to first_seen/day semantics | `trendscout/scoring.py` | mixed velocity basis within one run | Confirmed | card/Report show empty age; Phase 2: measure timestamp coverage per source | Owner |

## Suspected and unverified observations

| Observation | Why it is suspected | Evidence needed | Status |
|---|---|---|---|
| Duplicate "Discovery-only test" button seen in one user screenshot | Screenshot shows it twice; code renders once + "Load Mock Data" | Reproduce on current deploy (`526307c`+) | Not verified |

## Environment and operational limitations

- Vercel Hobby plan: no built-in password protection — app-level PIN is the gate.
- Curl from the agent sandbox to `*.vercel.app` is blocked; browser E2E is owner-side.
- Paid resources (Apify) are owner-triggered only; `MAX_SPEND_PER_RUN_USD=0.5` caps each run.

## Maintenance

Close an issue only when the resolution and verification are evidenced. Update `current-state.md` if capability status changes. Do not duplicate full issue analysis in other files.
