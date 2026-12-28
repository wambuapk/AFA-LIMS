# Malaba • engineering plan and traceability

Development baseline R0 is the supplied development brief only. The network proxy denied both [SRS Draft 0.2](https://docs.google.com/document/d/1mqOfBR5zvJPeH4qCkr178I1x_Ji4Fw8vwUWogdtE78A/edit) and [HS master](https://docs.google.com/spreadsheets/d/1Zk9vJouzqmx9r9SFGHjZsFzfwVxXxcPEBTcdw4XN3a4/edit), and the eCitizen reference. Revision currency and discrepancies cannot be established. Directorate and catalogue owner must compare signed editions, map sections 1–11, W01–W15, D01–D24, F01–F21, Q01–Q23 and T01–T08, and record differences before acceptance. No brand assets or reviewed translations supplied.

## Delivery order

1. Django/PostgreSQL shell, protected storage, assignment boundary, audit and empty database checks. ICT stack approval pending.
2. W01–W03 provisional grouping from brief. Sampling → physical receipt and custody → disposition and label. No automatic acceptance. Manual AFIIS references only. AFIIS retains all border decisions.
3. Reconciled tariff staging, site approvals and custody. Then validated resource registers, analytical evidence, QC propagation, technical review, independent release, immutable certificates, amendments, dispatch and returns.
4. Validate continuity, access, reconciliation and printer operation in isolation. Gate every operational rollout on authority and witnessed checks.
5. Conditional and independently gated after owner approval only — client area, statistical releases, external delivery, AFIIS, IMIS, instruments and consignment feeds. No public routes, SSO, payments or live recipients by default.

## Logical ERD (target, including pending components)

```mermaid
erDiagram
 User ||--o{ Assignment : holds
 Site ||--o{ Assignment : scopes
 Site ||--o{ PolicyVersion : publishes
 PolicyVersion ||--o{ Case : governs
 Assignment ||--o{ Case : originates
 Case ||--o{ FieldSample : groups
 Sampling |o--o| FieldSample : records
 FieldSample ||--o| Receipt : arrives
 Receipt ||--o| SampleDisposal : closes
 RetentionRule ||--o{ SampleDisposal : governs
 Receipt ||--|{ CustodyEvent : traces
 Receipt ||--o{ Portion : splits
 Receipt ||--o{ Referral : routes
 Receipt ||--o{ Result : supports
 Run ||--o{ Result : produces
 Run }o--o{ Resource : uses
 Run ||--o{ Check : gates
 Result ||--o{ Decision : binds
 Result ||--o{ CertificateVersion : freezes
 CertificateVersion ||--o{ Delivery : queues
 Assignment ||--o{ AuditEvent : performs
 ImportBatch ||--o{ Mapping : stages
```

## Permissions matrix (target, default deny)

| Active, current assignment | Read scope | Permitted changes |
|---|---|---|
| Requesting officer | own submissions and released copies | drafts, declarations, clarification |
| Reception | local submitted arrivals and intake evidence | receipt, labels, custody |
| Supervisor | local intake and exceptions | disposition, assignment, referral |
| Analyst | assigned masked bench work | competent observations and submission |
| Reviewer | delegated evidence | independent return or review |
| Signatory | delegated reviewed evidence | independent issue or withdrawal |
| Quality / resources | local assigned registers | controlled resources, holds and CAPA |
| Management | permitted aggregates | none |
| ICT | configuration and access metadata | approved identity and site administration only |
| Auditor | expressly scoped evidence during grant | none |
| Verified client | own approved submissions | clarification only |

## Requirements to checks (R0)

All checks require the empty schema or authorised de-identified evidence in isolation. The brief overrides **all** synthetic examples, fixtures, demonstrations, volume generation and synthetic acceptance protocols in any draft. Do not manufacture records. No signatures or approvals inferred. AT numbers below are reserved tracking slots with provisional engineering coverage only. Exact protocol pairings and witnessed criteria await the SRS.

|ID|Evidence required|Expected / planned check|Actual and status|
|---|---|---|---|
|W01–W03 / AT-01|empty PostgreSQL, then named accounts and genuine arrival|deny unauthorised access, draft distinct from expected, receipt starts custody once under concurrent retry|empty checks passed, pending data and witness|
|AT-02|documented seal discrepancy, printer and witness|bench blocked, same opaque code on audited reprint, reject mismatched scans|pending data and witness|
|AT-03|signed HS edition and site scope|preserve each code scheme and historical scope across changes|pending source|
|AT-04|approved run and failed check, recalled lot|trace affected results and reports, hold unreleased work|pending data|
|AT-05|delegation history and amendments|deny self-review, expired competence, changed evidence and held release, reproduce original PDF|pending data|
|AT-06|authorised end-to-end case|reconcile queues, export, returns, referral and first issue times|pending data|
|AT-07 / SEC-01–04|privacy rules, separate sites and clients, disclosure history|deny cross-scope downloads and differencing, validate privacy requests|pending rules and data|
|AT-08 / OPS-02 / OPS-03|approved volume, outage register and restore witness|prove recovery, reconciliation and proposed performance targets|empty restore passed, pending workload and witness|

D-01, D-02, D-03 and D-04 are individually unresolved. Directorate to supply exact decision text, authority, date and signed source for each. Do not assign guessed meanings. Pilot crop, test, method, limits, site scope, accreditation and activation remain undecided.
