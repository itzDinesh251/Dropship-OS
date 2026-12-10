# Project Profile

**Purpose:** Record verified project identity, domain-specific operating context, and safeguards.  
**Scope:** Project-specific facts that should not be assumed to apply to other repositories.  
**Last reviewed:** [YYYY-MM-DD]

> Complete this file by inspecting the repository and obtaining confirmation from the project owner where needed. This template is intentionally generic. Do not leave example values that could be mistaken for facts.

## 1. Project identity

- Project name: [Unknown / value]
- Repository: [URL or local path]
- Product or service purpose: [Verified description]
- Primary users / stakeholders: [Known / Unknown]
- Business or operational criticality: [Known / Unknown]
- Environments: [local / development / test / staging / production / other]
- Primary maintainers / owner: [Known / Unknown]

## 2. Technology and operating environment

- Languages and frameworks: [Verified]
- Runtime and supported versions: [Verified / Unknown]
- Build and package tools: [Verified / Unknown]
- Data stores: [Verified / Unknown]
- External services and integrations: [Verified / Unknown]
- Deployment platform: [Verified / Unknown]
- Required credentials or permissions: [Describe categories only; never record secret values]

## 3. Domain-specific safeguards

List project-specific invariants and prohibited actions. Examples of categories to assess (not assumptions that they apply):

- Financial transactions or trading
- Healthcare, safety, or other high-impact decisions
- Personal, confidential, or regulated data
- Payments, billing, or purchases
- Production infrastructure and customer-facing systems
- Physical devices or operational technology
- External communications or publication
- Destructive data operations
- Autonomous agents and delegated authority

For each applicable area, specify:
- Protected asset or process.
- Actions allowed without additional approval.
- Actions requiring explicit approval.
- Actions prohibited.
- Required validation, audit trail, or rollback.
- Responsible authorising role.

## 4. Environment and access boundaries

- Production access policy: [Unknown / documented rule]
- External service access policy: [Unknown / documented rule]
- Paid-resource usage policy: [Unknown / documented rule]
- Data export / sharing restrictions: [Unknown / documented rule]
- Secrets management approach: [Verified / Unknown]
- Backup and recovery expectations: [Verified / Unknown]

## 5. Project-specific change constraints

- Architecture that must be preserved: [Link to `architecture.md` / Unknown]
- Interfaces requiring compatibility: [Link to `interfaces-and-contracts.md` / Unknown]
- Dependencies requiring approval before change: [List / None confirmed]
- Migration requirements: [Known / Unknown]
- Release and deployment approvals: [Known / Unknown]

## 6. Evidence and open questions

| Item | Status (Verified / Not verified / Unknown) | Evidence or owner |
|---|---|---|
| Project purpose | [ ] | [ ] |
| Technology stack | [ ] | [ ] |
| Environments | [ ] | [ ] |
| Critical safeguards | [ ] | [ ] |
| Production boundaries | [ ] | [ ] |
| Release authority | [ ] | [ ] |

## Maintenance

Update this profile when durable project-level boundaries, domain safeguards, ownership, or environments change. Detailed implementation belongs in the other authoritative documentation files.
