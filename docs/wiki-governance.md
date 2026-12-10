# Optional Wiki and Knowledge-Base Governance

**Purpose:** Prevent drift between repository documentation and any supplementary Wiki, portal, or knowledge base.  
**Scope:** GitHub Wiki or equivalent human-facing knowledge portal.  
**Last reviewed:** [YYYY-MM-DD]

## 1. Source of truth

The repository is authoritative for:
- Agent instructions.
- Technical architecture and implementation details.
- Interfaces, schemas, and contracts.
- Constraints and safeguards.
- Testing procedures and evidence.
- Known issues and current implementation state.

A Wiki or portal is supplementary. It may provide human-oriented navigation, onboarding, conceptual explanations, user guides, and operational procedures, but must not become a competing source of technical truth.

## 2. When a Wiki adds value

Create or maintain a Wiki only when it provides a clear benefit, such as:
- Human-friendly project overview and navigation.
- User workflows and product guidance.
- Onboarding guides.
- Cross-document explanations.
- Operational procedures for defined audiences.

Do not create a Wiki merely to copy repository Markdown.

## 3. Content rules

- Link to authoritative repository documentation wherever possible.
- Avoid duplicating technical contracts, constraints, agent instructions, test commands, or issue registers.
- Identify the intended audience and owner for each Wiki page.
- Include links to source documentation and last-reviewed date.
- Mark environment-specific instructions and assumptions.
- Do not publish confidential, sensitive, or unapproved material.

## 4. Maintenance

When repository documentation or implementation changes:
1. Identify affected Wiki pages.
2. Check whether each page has become inaccurate.
3. Update or retire affected content.
4. Confirm links and navigation.
5. Record any blocked update or permission limitation.

If Wiki access or permissions are unavailable, report that fact and provide a proposed structure. Do not claim a Wiki was created or updated unless it was.

## 5. Suggested navigation

- Home / project overview
- Getting started
- User workflows
- Developer onboarding
- Architecture overview (links to repository)
- Operational guides
- Troubleshooting (links to issue register and support process)

Keep repository Markdown as the technical source of truth.
