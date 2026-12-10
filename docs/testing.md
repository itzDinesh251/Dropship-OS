# Testing and Verification Guide

**Purpose:** Provide evidence-based setup, build, test commands, test inventory, and verification procedures.  
**Scope:** Actual commands and procedures supported by this repository.  
**Last reviewed:** [YYYY-MM-DD]

## Relationship to the testing policy

`TESTING_STRATEGY.md` defines the universal four-level test-selection policy and when to escalate. This file owns the actual commands, prerequisites, test inventory, fixtures, environment variables, and repository-specific limitations. Keep the two documents complementary; do not duplicate the policy here.

## 1. Environment prerequisites

| Requirement | Version / configuration | Evidence | Status |
|---|---|---|---|
| Runtime | [Unknown] | [Config / docs] | [Verified / Not verified] |
| Package manager | [Unknown] | [Lockfile / config] | [ ] |
| External services | [Unknown] | [Config / code] | [ ] |
| Environment variables | [Names only; never values] | [Config / code] | [ ] |

## 2. Setup and execution commands

For every command, state whether it was actually executed.

| Purpose | Exact command | Executed? | Result / evidence | Preconditions / risks |
|---|---|---|---|---|
| Install | `[command]` | [Yes / No] | [Result] | [ ] |
| Start development | `[command]` | [Yes / No] | [Result] | [ ] |
| Build | `[command]` | [Yes / No] | [Result] | [ ] |

Never invent commands. Commands found in configuration but not executed must be labelled `Identified, not executed`.

## 3. Test inventory

| Test layer | Framework / command | Coverage | Executed? | Result |
|---|---|---|---|---|
| Unit | [Unknown] | [ ] | [ ] | [ ] |
| Integration | [Unknown] | [ ] | [ ] | [ ] |
| End-to-end | [Unknown] | [ ] | [ ] | [ ] |
| Static analysis / lint | [Unknown] | [ ] | [ ] | [ ] |
| Build / packaging | [Unknown] | [ ] | [ ] | [ ] |
| Security checks | [Unknown] | [ ] | [ ] | [ ] |

## 4. Change verification procedure

1. Identify changed components and their consumers.
2. Select targeted tests for the changed behaviour.
3. Run relevant unit tests.
4. Run integration tests for affected boundaries where safe and available.
5. Run end-to-end tests where they provide meaningful coverage.
6. Run build, lint, type, and static-analysis checks that apply.
7. Validate compatibility and migration behaviour where relevant.
8. Inspect logs and outputs for errors and sensitive data.
9. Record exact commands, environment, result, and limitations.
10. Run broader regression checks proportionate to impact.

## 5. Evidence labels

- **PASS:** Executed and passed.
- **FAIL:** Executed and failed.
- **NOT RUN:** Not executed.
- **NOT VERIFIED:** Insufficient evidence.
- **NOT APPLICABLE:** Does not apply, with reason.

A source-code review is not a runtime test. A mock is not proof of real integration behaviour. A unit test is not an end-to-end test. A successful build does not prove correct runtime behaviour.

## 6. Safety boundaries

Do not run tests that may:
- Modify or delete production or user data.
- Trigger real transactions, external communications, or physical actions.
- Access production systems or sensitive records without approval.
- Incur paid usage or external charges without approval.
- Bypass authentication, authorisation, or safety controls.

Use isolated test environments, synthetic data, and approved sandboxes where possible. Record when a real external environment was not tested.

## 7. Test results log

| Date | Change / commit | Command or procedure | Result | Environment | Notes |
|---|---|---|---|---|---|
| [YYYY-MM-DD] | [Commit] | [Exact command] | [Status] | [Environment] | [Evidence / limitation] |

## Maintenance

Keep this guide aligned with actual repository configuration and test infrastructure. Record whether each command was executed; do not convert inferred commands into verified instructions.
