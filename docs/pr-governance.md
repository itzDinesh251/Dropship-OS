# Pull Request Review, Approval, and Merge Governance

**Purpose:** Establish a consistent, tool-independent control process for reviewing and merging changes.  
**Scope:** All code, configuration, infrastructure, data, and documentation pull requests unless a stricter policy applies.  
**Last reviewed:** [YYYY-MM-DD]

## 1. Principles

1. Every material change must be reviewable and supported by evidence.
2. The agent or person implementing a change must not be the sole reviewer or approve their own work.
3. Review must inspect the actual PR diff and current commit, not rely only on the implementation agent's summary.
4. Review findings must distinguish confirmed defects, risks, questions, and unverified areas.
5. No merge without explicit approval from the repository owner or an authorised human decision-maker.
6. No agent may merge, deploy, or enable auto-merge unless explicitly authorised for that specific action.
7. Tests must not be weakened, removed, skipped, or misrepresented merely to obtain a green status.
8. Review the exact PR head commit. If it changes after review, re-review the changed scope.
9. Separate unrelated changes where this improves reviewability and rollback.
10. Follow any stricter repository, organisation, regulatory, or release policy.

## 2. Roles and separation of duties

### Implementation contributor

May:
- Inspect, plan, implement, test, document, and commit authorised changes.
- Create a branch and open or update a PR.
- Provide a factual summary, test evidence, risks, and known limitations.
- Respond to review comments and submit corrections.

Must not:
- Self-approve the PR.
- Present unrun tests as passed.
- Hide material limitations or unrelated changes.
- Merge or deploy without explicit authorisation.

### Independent reviewer

The reviewer must be separate from the implementation activity. This may be a human reviewer or a different AI agent/tool explicitly assigned to review.

Must:
- Inspect the actual diff and relevant surrounding implementation.
- Verify the PR scope against the requirement and acceptance criteria.
- Examine tests and evidence rather than trusting claims.
- Assess correctness, regressions, security, privacy, data integrity, compatibility, operational safety, and maintainability as relevant.
- Check whether documentation and handover are accurate.
- State what was inspected, what was executed, and what remains unverified.
- Issue one recommendation: `APPROVE`, `REQUEST CHANGES`, or `HOLD`.

The reviewer must not merge the PR. An AI review is an aid to decision-making, not a substitute for required human or organisational approval.

### Repository owner / authorised human approver

- Receives a concise evidence-based review report.
- Decides whether to approve, request changes, or reject the PR.
- Explicitly authorises merge and release actions.
- Owns exceptions to project constraints and approval boundaries.

The process should reduce the burden of reviewing every line personally by surfacing evidence, material risks, and actionable findings. It does not transfer final accountability away from the authorised human.

## 3. Required PR lifecycle

1. **Scope:** Define objective, acceptance criteria, boundaries, and affected components.
2. **Branch:** Work on a dedicated branch unless repository policy specifies otherwise.
3. **Implementation:** Make the smallest coherent change; preserve unrelated work.
4. **Self-check:** Inspect the full diff, remove accidental files, check secrets, and confirm scope.
5. **Verification:** Run relevant safe tests and record exact commands and results.
6. **Documentation:** Update authoritative documentation and session handover.
7. **PR creation:** Provide purpose, scope, implementation summary, tests, risks, limitations, and linked issues.
8. **Independent review:** Reviewer inspects the current PR head and evidence.
9. **Correction:** Resolve findings and request another review when the diff changes materially.
10. **Human decision:** Repository owner or authorised approver explicitly approves.
11. **Merge:** Only after approval and required CI/status checks; merge authority must be explicit.
12. **Post-merge:** Verify the merged commit and record any required release or deployment status separately.

## 4. Review gates

The reviewer must assess applicable gates:

| Gate | Review question |
|---|---|
| Scope | Does the diff meet the request without unrelated changes? |
| Correctness | Does the implementation behave as intended? |
| Regression | Could existing workflows or consumers break? |
| Tests | Are tests relevant, meaningful, and adequate for risk? |
| Evidence | Are test claims accurate and reproducible? |
| Security / privacy | Are permissions, secrets, and sensitive data protected? |
| Data integrity | Are persistence, migrations, and recovery safe? |
| Interfaces | Are APIs, schemas, events, and compatibility handled? |
| Operational safety | Could the change trigger consequential or destructive behaviour? |
| Documentation | Are authoritative docs and handover accurate? |
| CI / build | Are required checks passing on the current PR head? |
| Limitations | Are untested paths, assumptions, and known risks explicit? |

Mark each gate `PASS`, `FAIL`, `NOT VERIFIED`, or `NOT APPLICABLE` with a short rationale. Do not mark a gate as passed based on an unsupported assertion.

## 5. Finding severity

- **Critical:** Immediate security, data-loss, safety, or severe operational risk. Must block merge.
- **High:** Major functional failure, serious regression, or material contract break. Must block merge.
- **Medium:** Meaningful defect or risk with a bounded impact. Normally resolve before merge; any exception requires explicit human acceptance.
- **Low:** Minor issue, maintainability concern, or non-blocking improvement. May be recorded for follow-up.
- **Informational:** Observation or suggestion, not a defect.

Each finding should include:
- Location (file and line or exact symbol).
- Evidence and reproduction where possible.
- Impact and conditions.
- Recommended correction.
- Severity and merge-blocking status.

Avoid speculative findings presented as facts. Explain uncertainty.

## 6. Verification evidence model

Report evidence by type; do not collapse unlike checks into a generic “tested” claim.

| Evidence type | What it establishes | What it does not establish by itself |
|---|---|---|
| Source inspection | Code structure and apparent logic | Runtime behaviour |
| Unit tests | Tested units under test conditions | Full integration or user workflow |
| Integration tests | Tested component boundaries | All production conditions |
| End-to-end tests | Tested workflow in stated environment | Untested workflows or production safety |
| Build / static analysis | Compilation or configured static checks | Correct runtime behaviour |
| Mock / simulation | Behaviour under simulated conditions | Real external-system behaviour |
| External-system test | Observed behaviour against named environment | Other environments or future state |
| Deployment / production verification | Observed result in named deployed environment | General correctness beyond observed scope |

For each test, state command/procedure, environment, result, and relevant output or CI link. If not run, say `NOT RUN` and why. Follow `docs/testing.md`.

## 7. Standard review report

```text
PR:
Title:
Author / implementation agent:
Reviewer:
Reviewed commit SHA:
Review date:

Recommendation: APPROVE / REQUEST CHANGES / HOLD

1. Scope and acceptance criteria
2. Summary of actual changes
3. Findings (severity, location, evidence, impact, correction)
4. Review gates (PASS / FAIL / NOT VERIFIED / NOT APPLICABLE)
5. Tests and checks executed (exact commands/results)
6. Tests and areas not verified (and why)
7. Security, privacy, data and operational-safety assessment
8. Compatibility and regression assessment
9. Documentation and handover assessment
10. Residual risks and required human decisions
11. Rationale for recommendation
```

## 8. Approval and merge controls

- Approval must be explicit and attributable to an authorised person.
- A positive AI review does not constitute human approval.
- No auto-merge by default.
- Do not merge while Critical or High findings remain open.
- Medium findings require resolution or explicit documented acceptance by the authorised human.
- Confirm required CI checks apply to the exact current PR head.
- If the PR head changes after approval, determine whether re-review and re-approval are required; material changes require both.
- Verify the merge result and record the merged commit.
- Deployment/release is a separate controlled action and must follow its own approval process.

## 9. PR quality and separation

Split changes when they have independent purpose, risk, reviewer, release timing, or rollback needs. Avoid splitting so aggressively that the change cannot be understood or tested. Keep generated files and unrelated formatting changes out unless required.

## 10. Governance configuration

The repository owner should specify any stricter rules for:
- Required reviewer count and reviewer independence.
- CODEOWNERS / protected branches / status checks.
- Signed commits or attestations.
- Required security, accessibility, compliance, or performance checks.
- Release and deployment approvals.
- Emergency changes and post-hoc review.

If these rules are unknown, record `Unknown` and do not assume the repository enforces them.
