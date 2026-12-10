# Current Functional State

**Purpose:** Inventory significant capabilities and their evidenced implementation status.  
**Scope:** What the project currently does, not what it is intended to do.  
**Last reviewed:** [YYYY-MM-DD]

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
| [Capability] | [Observed behaviour] | [Status] | [Paths] | [Test, execution, or inspection evidence] | [Known gaps] |

## Important workflows

For each critical workflow, document:
1. Trigger / entry point.
2. Main components involved.
3. Data or state changes.
4. External dependencies.
5. Success and failure outcomes.
6. Verification evidence and gaps.

## Coverage gaps

- Features with no tests: [Known / Unknown]
- Features implemented but not exercised: [List]
- Environment-dependent capabilities: [List]
- Capabilities requiring external credentials or services: [List]

## Maintenance

Update status only when new evidence supports the change. Detailed defect records belong in `docs/known-issues.md`; architecture belongs in `docs/architecture.md`.
