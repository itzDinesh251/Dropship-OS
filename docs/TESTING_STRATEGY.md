# Testing Strategy

**Purpose:** Define a risk-based, repeatable and efficient policy for selecting and executing tests.  
**Scope:** All code, configuration, data, infrastructure and documentation changes that affect executable behaviour or delivery.  
**Status:** Canonical test-selection policy  
**Last reviewed:** [YYYY-MM-DD]

This policy governs **which level of testing to run and when**. The companion `testing.md` owns the repository-specific test inventory, prerequisites, exact commands, fixtures, environment variables and known test limitations. Do not duplicate command inventories here.

## 1. Principles

1. Select tests based on changed behaviour, dependency impact and risk—not habit.
2. Run the smallest meaningful test set during implementation to obtain fast feedback.
3. Expand coverage at feature, integration and release checkpoints.
4. Do not run the full suite after every small edit unless risk or test architecture justifies it.
5. Never omit a relevant test solely to save time.
6. Do not weaken, delete, skip or loosen tests to obtain a passing result.
7. A passing test proves only the behaviour it actually exercises.
8. Keep mandatory CI protection intact even when local development uses targeted tests.
9. Report exact commands, actual results and deferred checks. Never claim an unexecuted check passed.
10. Use isolated environments and synthetic data for tests with external or consequential side effects.

## 2. Four-level testing model

### Level 1 — Targeted tests

**When:** After a small code change, local edit or focused defect correction.

Run the tests directly covering the changed unit or behaviour, plus immediate dependencies when necessary. Examples:
- A calculation change: relevant calculation, boundary and invalid-input tests.
- A user-interface component change: component logic and directly affected interaction tests.
- An API handler change: handler, request validation and response-contract tests.
- A persistence change: repository/data-access tests and affected schema checks.
- An authentication or authorization change: relevant permission, denial and session tests.
- A configuration or build change: corresponding parser, configuration or build validation.
- A documentation-only change: Markdown, link or formatting validation, if available.

**Objective:** Fast feedback while actively implementing. If no targeted test exists, identify that gap and use the closest meaningful safe check; add a regression test when appropriate.

### Level 2 — Related regression tests

**When:** After completing a feature, bug fix or coherent group of related changes.

Run:
- All directly affected tests.
- Tests for dependent modules and consumers.
- Relevant integration and contract tests.
- Compatibility, migration or persistence tests where affected.
- Negative-path and failure-handling tests for changed boundaries.

Select by dependency path, not just by filenames. A shared service may affect several callers even if only one source file changed.

**Objective:** Establish that the feature works across its immediate system boundaries and has not broken dependent behaviour.

### Level 3 — Full regression

**When:**
- Before declaring an integrated task complete.
- Before preparing a PR update where the change affects application behaviour.
- After substantial refactoring or architectural changes.
- Before a release candidate or agreed integration checkpoint.

Run the repository's complete mandatory automated regression suite and applicable quality gates, which may include:
- Complete unit and component tests.
- Complete integration and contract suites.
- Static analysis, linting and type checks.
- Build and packaging checks.
- Migration validation.
- Security checks required by project policy.
- Relevant platform- or language-specific suites.

Report passed, failed, skipped and not-run checks separately. A skipped test is not a pass. Use actual commands documented in `testing.md`.

**Objective:** Detect cross-component regressions before integration or release review.

### Level 4 — Acceptance and release validation

**When:**
- Before merge or release when required by repository policy.
- Before enabling a materially new capability.
- Before changes to security-, safety-, financial-, privacy- or data-integrity-critical behaviour.
- Before production rollout where the change warrants it.

Include full regression plus relevant acceptance evidence:
- Browser, desktop, mobile or device-level acceptance tests for affected user journeys.
- End-to-end workflows across relevant services.
- External integration tests in an approved sandbox or test environment.
- Upgrade, migration, backup/restore and persistence validation where affected and safe.
- Security, authorization and abuse-case verification for sensitive changes.
- Performance, load or resilience testing when risk and expected workload justify it.
- Human acceptance or domain-owner review where required.
- Production-like configuration validation without unauthorized production changes.

Do not claim real-world acceptance when only mocks, simulations or local substitutes were used. Record environmental limits explicitly.

**Objective:** Establish release readiness for the specific risk and operating context—not claim that all possible behaviours are proven.

## 3. Test-selection matrix

Adapt this matrix to the actual repository. It describes categories, not assumed file names or commands.

| Change area | Minimum targeted coverage | Expand regression to |
|---|---|---|
| UI component or view | Component logic, state and affected interactions | Related user journeys and browser acceptance |
| Shared frontend state or navigation | State transitions, routing and dependent components | Cross-view navigation and end-to-end flows |
| Domain/business logic | Normal, boundary, invalid and failure cases | Consumers, workflows and contract tests |
| API endpoint or handler | Request validation, authorization, response and error cases | API integration, consumers and end-to-end flows |
| Shared service or library | Unit tests for changed behaviour and public contract | All known dependent modules and integration tests |
| Authentication/authorization | Allowed, denied, unauthenticated and privilege-boundary cases | Session lifecycle and protected workflows |
| Database schema or migrations | Migration and repository tests | Persistence, compatibility, upgrade and recovery validation |
| Data pipeline or background job | Transformation, validation, retry and idempotency cases | Scheduling, downstream consumers and failure recovery |
| External integration or adapter | Contract tests, timeout/error handling and isolated adapter tests | Sandbox integration; real environment only when authorized |
| Concurrency or asynchronous processing | Ordering, duplicate, race and cancellation cases | Load/resilience and full workflow regression as relevant |
| Security-sensitive code | Focused abuse cases, authorization and input validation | Security review and broader protected workflows |
| Configuration or deployment code | Parsing, validation, defaults and build/deployment validation | Environment-specific smoke checks and rollback review |
| Performance-sensitive code | Correctness tests plus a relevant benchmark/profile | Representative workload and regression comparison |
| CSS, styling or visual assets only | Build and relevant visual/snapshot checks | Browser/device visual acceptance; backend suites only if behaviour is affected |
| Documentation only | Link, spelling, formatting or structural validation where available | No application regression unless executable configuration or generated output changed |
| Test infrastructure only | Tests for test tooling/configuration | Confirm required suites still discover and execute correctly |

A file may participate in several behaviours. Select tests based on the actual dependency graph and changed contract, not a one-file-to-one-suite assumption.

## 4. Efficient test execution

Before selecting tests:

1. Inspect the actual test runner, test scripts, directory layout, tags, naming conventions and CI workflows.
2. Determine whether the runner supports individual files, test-name patterns, tags or project selection.
3. Use existing targeted execution features first.
4. Add concise scripts only when they genuinely improve discoverability or reliability.
5. Do not add scripts that simply rename the same full test command.
6. Do not add dependencies solely to create a test-selection wrapper.
7. Keep a documented mapping between important components and relevant tests where the repository is large enough to justify it.
8. Reuse results only when source revision, relevant inputs, environment and test command are unchanged. Do not treat stale results as evidence for new code.

Script names such as focused/unit, integration, static-analysis and full-regression are illustrative only. Create scripts only when supported by the repository. Exact commands belong in `testing.md`.

## 5. CI and pull request policy

Local test selection and CI protection serve different purposes.

- Local development SHOULD use Level 1 and Level 2 to reduce feedback time.
- CI for pull requests SHOULD run the repository's mandatory full regression and quality gates, unless a documented and approved policy defines narrower required checks for a specific change class.
- Do not remove or weaken existing required checks without explicit human approval.
- Do not change branch protection or merge requirements as part of ordinary feature work.
- Inspect workflows for duplicate execution. Consolidate only when equivalent coverage, required status checks, permissions and failure visibility are preserved.
- Avoid running the same expensive suite multiple times in parallel without a clear reason.
- Keep optional, expensive, platform-specific or credential-dependent tests distinct from mandatory checks.
- A green CI result does not replace independent code review or required human approval.

## 6. Safe handling of tests with side effects

Classify tests that may write data, contact external systems, incur cost, send messages, change infrastructure or trigger physical/financial actions.

Before execution, verify:
- The environment is isolated and intended for testing.
- Test credentials and accounts are distinct from production.
- Test data is synthetic or approved.
- The action is reversible or has a verified cleanup/recovery plan.
- Costs, rate limits and external effects are understood.
- The user or authorized owner has approved consequential actions.

Do not execute production operations, destructive migrations, real transactions, external communications or paid-service tests without explicit authorization. Prefer mocks for unit tests, fakes or local services for integration tests, and approved sandboxes for external acceptance tests. Clearly label what each substitute does and does not prove.

## 7. Risk-based escalation

Escalate testing beyond the minimum level when:
- The change affects a public interface or shared component.
- It touches authentication, authorization, secrets or security boundaries.
- It affects money, safety, privacy, legal obligations or critical business data.
- It alters persistence, migrations, concurrency or irreversible operations.
- It has broad dependency reach or uncertain blast radius.
- The test suite has known gaps around the changed behaviour.
- The change is difficult to roll back or observe.
- A prior defect or incident indicates elevated risk.

A small diff is not necessarily low risk. A one-line change to a permission check or financial calculation may require Level 4 validation.

## 8. Required test report

Every substantive implementation handover or PR update MUST include:

**Change:** Concise description of the behaviour changed.

**Risk:** Low / Medium / High, with a brief reason.

**Tests selected:** Exact commands and test categories, with why they were selected.

**Results:** PASS / FAIL / NOT RUN / NOT VERIFIED / NOT APPLICABLE for each check, including counts where available.

**Broader tests deferred:** What was not run and why. State residual risk.

**Next checkpoint:** The next testing level or approval required before integration, merge or release.

Do not report only a total pass count if failures, skipped tests or separate test layers are hidden by it.

## 9. Maintenance and ownership

- `docs/TESTING_STRATEGY.md` owns the universal testing policy and level-selection model.
- `docs/testing.md` owns actual repository commands, prerequisites, test inventory, fixtures, environment setup and known limitations.
- `AGENTS.md` contains the mandatory instruction to follow both documents.
- Project-specific safety and domain validation requirements remain in `docs/project-profile.md` and `docs/constraints.md`.

Update this strategy when the testing approach materially changes. Do not copy command inventories or project-specific test counts into this policy. Test counts are time-sensitive and must be discovered from the current repository.
