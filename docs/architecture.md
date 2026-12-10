# Architecture

**Purpose:** Describe the architecture that exists in the repository.  
**Scope:** Components, dependencies, deployment shape, integrations, and data flow.  
**Last reviewed:** [YYYY-MM-DD]

## 1. Overview

[Describe the verified architecture in plain language. Do not describe a proposed target architecture as if it exists.]

## 2. Technology stack

| Layer / concern | Technology and version | Evidence | Status |
|---|---|---|---|
| Frontend / client | [Unknown] | [Paths/config] | [Verified / Not verified] |
| Backend / services | [Unknown] | [Paths/config] | [ ] |
| Data / persistence | [Unknown] | [Paths/config] | [ ] |
| Infrastructure / deployment | [Unknown] | [Paths/config] | [ ] |
| Build / tooling | [Unknown] | [Paths/config] | [ ] |

## 3. Components and responsibilities

| Component | Responsibility | Main paths | Dependencies | Verification |
|---|---|---|---|---|
| [Component] | [Verified responsibility] | [Relative paths] | [Dependencies] | [Evidence / unknown] |

## 4. Data flow and execution

[Describe verified runtime flows, entry points, background jobs, event flows, data transformations, and persistence. Identify unverified paths.]

## 5. External integrations

| Integration | Purpose | Direction / protocol | Authentication category | Failure behaviour | Status |
|---|---|---|---|---|---|
| [Name] | [Purpose] | [Verified / Unknown] | [Do not include secrets] | [Verified / Unknown] | [ ] |

## 6. Architecture diagram

Add a Mermaid diagram only when it clarifies verified relationships. Label unknown or inferred relationships explicitly.

```mermaid
flowchart LR
    A["Entry point (verify)"] --> B["Component (verify)"]
    B --> C["Dependency (verify)"]
```

Replace the placeholder diagram or remove it if evidence is unavailable.

## 7. Decisions and constraints

Record implementation decisions that are evident from the repository and link to `docs/context.md` for durable decisions and `docs/constraints.md` for invariants.

## 8. Unknowns and investigation

- [Unknown area, evidence needed, and suggested investigation]

## Maintenance

Update this file when architecture, component responsibilities, dependencies, data flow, or deployment structure changes. API and schema details belong in `interfaces-and-contracts.md`.
