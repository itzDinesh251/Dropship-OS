# Testing and Verification Guide

**Purpose:** Provide evidence-based setup, build, test commands, test inventory, and verification procedures.
**Scope:** Actual commands and procedures supported by this repository.
**Last reviewed:** 2026-12-10 (166 tests at the session-end ritual commit)

## Relationship to the testing policy

`TESTING_STRATEGY.md` defines the universal four-level test-selection policy and when to escalate. This file owns the actual commands, prerequisites, test inventory, fixtures, environment variables, and repository-specific limitations.

## 1. Environment prerequisites

| Requirement | Version / configuration | Evidence | Status |
|---|---|---|---|
| Runtime | CPython 3.11+ | `requirements.txt`, Vercel runtime | Verified |
| Package manager | venv + pip | `README.md` setup block | Verified |
| External services | None required for tests (network paths mocked; mock fixture mode is $0) | test suite runs green offline | Verified |
| Environment variables | Names only: `APP_PASSWORD`, `APIFY_TOKEN`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `GOOGLE_SHEET_ID`, `GOOGLE_SERVICE_ACCOUNT_JSON`/`_FILE`, `USE_MOCK_DISCOVERY`, `DATA_DIR`, `MAX_SPEND_PER_RUN_USD`, `LOGIN_MAX_ATTEMPTS`, `LOGIN_LOCKOUT_MINUTES`, `LOGIN_FAIL_DELAY_S`, `SESSION_TTL_DAYS`, `AUTODS_WEBHOOK_URL`, `DSERS_WEBHOOK_URL` | `trendscout/config.py`, `_env_rows_html` | Verified |

## 2. Setup and execution commands

| Purpose | Exact command | Executed? | Result / evidence | Preconditions / risks |
|---|---|---|---|---|
| Install | `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt` | Yes | PASS (re-run each session; `.venv` does not persist between sandbox sessions) | — |
| Test | `.venv/bin/python -m pytest -q` | Yes | PASS — 166 passed (2026-12-10, ritual re-run) | none; suite is hermetic |
| Run pipeline (demo) | `python main.py --demo` | Identified, not executed (sandbox policy) | — | Owner-run; $0 demo catalog |
| Run pipeline (dry) | `python main.py --dry-run` | Identified, not executed | — | Writes `data/review_queue.csv` |

## 3. Test inventory

| Test layer | Framework / command | Coverage | Executed? | Result |
|---|---|---|---|---|
| Unit / integration (pytest) | `.venv/bin/python -m pytest -q` | 14 files, 166 tests | Yes | PASS |
| — `tests/test_web.py` | | auth, lockout, dashboard views, decide flow, redaction of responses | Yes | PASS |
| — `tests/test_discovery_test.py` | | disc-test path, mock mode, run history, panel, tabs, date groups, report tab, view separation, JS entity regression | Yes | PASS |
| — `tests/test_js_behavior.py` | | real `_SCRIPT` executed in node against a fake DOM: pick/pSrc/pEmpty, report mode, last-run restore | Yes | PASS (needs node; skipped if absent) |
| — `tests/test_pipeline.py`, `test_trendscout_pipeline.py` | | stage chaining, persistence of run+candidates | Yes | PASS |
| — `tests/test_trendscout_rules.py` | | domain-boundary safety, FX honesty, ranking defaults, upsert continuity | Yes | PASS |
| — `tests/test_score.py`, `test_normalize.py`, `test_sheets.py`, `test_storage.py`, `test_supabase_store.py`, `test_env_parsing.py`, `test_apify_compat.py`, `test_redaction.py` | | scoring, normalization, stores, config, apify shim, log scrubbing | Yes | PASS |
| End-to-end (browser) | manual on Vercel Preview | UI flows | Owner-side | NOT VERIFIED from sandbox (curl to `*.vercel.app` blocked) |
| Static analysis / lint | none configured | — | — | NOT APPLICABLE |
| Security checks | redaction + auth tests in pytest | leak-audit rule | Yes | PASS |

## 4. Change verification procedure

1. `git fetch` + confirm working base; identify changed components and consumers.
2. Run targeted tests for the changed behaviour, then the full suite (it is fast: ~2 s).
3. For UI changes: render smoke-check via `trendscout.web.dashboard_html(...)` and assert key markers; browser E2E is owner-side.
4. For deploy-affecting changes: push to the feature branch, then verify the deployment's **served** `gitSource.sha` equals the pushed commit.
5. Inspect outputs for secret leakage (leak-audit rule).
6. Record exact commands, results, and limitations in `docs/session.md`.

## 5. Evidence labels

- **PASS:** Executed and passed. **FAIL:** Executed and failed. **NOT RUN:** Not executed.
- **NOT VERIFIED:** Insufficient evidence. **NOT APPLICABLE:** Does not apply, with reason.
- A source-code review is not a runtime test. A mock is not proof of real integration behaviour.

## 6. Safety boundaries

Do not run tests that may incur paid usage (live Apify), trigger real imports/communications, or touch production data. The suite mocks all network calls. Live runs are owner-triggered from the Preview UI. Never read secret values to "make a test pass"; tests sign their own session cookies (`sign_session`) and use fake stores.

## 7. Test results log

| Date | Change / commit | Command or procedure | Result | Environment | Notes |
|---|---|---|---|---|---|
| 2026-12-10 | `9a310ba` | `.venv/bin/python -m pytest -q` | PASS (166) | sandbox | navigation continuity + node-harness restore test |
| 2026-12-10 | `2546bb4`, `12fb718` | `.venv/bin/python -m pytest -q` | PASS (165) | sandbox | vanish-on-tabs + report-cards + empty-state fixes |
| 2026-12-10 | `27515d6` | `.venv/bin/python -m pytest -q` | PASS (163) | sandbox | pick() restore + full tab registry |
| 2026-12-10 | `526307c` | `.venv/bin/python -m pytest -q` | PASS (162) | sandbox | UI fix + redesign + home page |
| 2026-12-10 | `e135a88` | `.venv/bin/python -m pytest -q` | PASS (161) | sandbox | docs-only since `b3bd0de` |
| 2026-12-10 | `b3bd0de` | `.venv/bin/python -m pytest -q` | PASS (161) | sandbox | page views + report tab |

## Maintenance

Keep this guide aligned with actual repository configuration and test infrastructure. Record whether each command was executed; do not convert inferred commands into verified instructions.
