# Known Issues and Technical Limitations

**Purpose:** Maintain an evidence-based register of defects, gaps, debt, and operational limitations.  
**Scope:** Confirmed issues and clearly separated suspected or unverified observations.  
**Last reviewed:** [YYYY-MM-DD]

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
| [ISSUE-001] | [Defect / gap / debt / limitation / missing test] | [Facts] | [Evidence] | [Impact] | [Status] | [Known / none] | [Owner / unassigned] |

## Suspected and unverified observations

| Observation | Why it is suspected | Evidence needed | Status |
|---|---|---|---|
| [Observation] | [Reason] | [Reproduction, logs, environment, test] | Not verified |

## Environment and operational limitations

[Document verified runtime, platform, version, permission, capacity, or service dependencies.]

## Maintenance

Close an issue only when the resolution and verification are evidenced. Update `current-state.md` if capability status changes. Do not duplicate full issue analysis in other files.
