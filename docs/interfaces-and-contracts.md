# Interfaces and Technical Contracts

**Purpose:** Define the actual interfaces on which components and external consumers depend.  
**Scope:** APIs, schemas, events, function/module boundaries, data formats, and compatibility expectations.  
**Last reviewed:** [YYYY-MM-DD]

## 1. Interface inventory

| Interface | Provider | Consumer | Location | Contract source | Status |
|---|---|---|---|---|---|
| [Name] | [Component] | [Component / external] | [Path] | [Schema / code / spec] | [Verified / Not verified] |

## 2. HTTP / RPC APIs

For each endpoint or operation, record only verified details:

- Name and path:
- Method / protocol:
- Authentication and authorisation:
- Request schema:
- Response schema:
- Error responses:
- Validation rules:
- Idempotency / retry behaviour:
- Versioning and compatibility:
- Evidence (source paths and tests):

## 3. Events and asynchronous contracts

Document event names, producers, consumers, payload schemas, ordering assumptions, delivery guarantees, retries, dead-letter handling, and evidence.

## 4. Data and persistence contracts

Document schemas, important fields, identifiers, constraints, ownership, lifecycle, migrations, and compatibility. Do not include real secrets or sensitive production records.

## 5. Internal module contracts

Record important public functions, classes, service boundaries, inputs, outputs, side effects, exceptions, and dependency expectations.

## 6. External integrations

Document protocol, endpoint/configuration location (not secret values), authentication mechanism category, rate limits, failure handling, timeouts, retries, and test/sandbox availability.

## 7. Breaking-change risks

| Contract | Consumers affected | Risk | Compatibility / migration requirement |
|---|---|---|---|
| [Contract] | [Known / Unknown] | [Assessment] | [Requirement] |

## 8. Unknowns

List contracts that are inferred, undocumented, or dependent on unavailable environments. Mark them `Not verified`.

## Maintenance

Update this file whenever an interface, schema, event, persisted format, or compatibility requirement changes. Architecture belongs in `architecture.md`; issue details belong in `known-issues.md`.
