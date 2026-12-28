# Laboratory quality controls

The register uses the user-supplied AFA Laboratory Quality Management System Manual, authority-wide controlled draft, November 2026, sections 15 and 33–33.1. The supplied food safety SOPs and form index informed the links to the laboratory registers. Use AFA's controlled copy of the standard for formal assessment.

The 29 topics cover sections 4–8 at a summary level. Local prompts do not reproduce the standard. The register is an aid for the laboratory's gap assessment. No compliance percentage, grant of authority, validation or accreditation follows from recording evidence. Review subclauses and scope exceptions separately against the controlled requirements. AFA must confirm the management system option, obligations, personnel, controls and accredited scope for each site.

## Use the register

Open **Quality Reviews** in the signed-in workspace. Filter by section and, where available, assessment status. Open a topic for the manual reference and forms allowed by the current assignment. Download the filtered Excel checklist for offline review. It includes prompts and permitted status information. The owner, evidence and action columns are intentionally blank to protect internal records. Store completed copies in approved storage and reconcile manually. All 21 supplied forms, plus the supporting registers and workflow drafts, show related quality topics in the online editor and on both visible Excel tabs.

| Assignment | Access |
| --- | --- |
| Quality and supervisor | Site assessments, evidence references, versions and reminders for open actions |
| Director | Site status and deadlines with no owner references, evidence or case records |
| ICT | Site data and information controls under 7.11 only, including assessments and reminders |
| Other internal assignments | Guidance and links only where the role permits the underlying form |
| Client or guest | No access to the internal register |

An assessment is a snapshot for one topic at a site. Cite the controlled procedure version, responsible person reference and review reason. For an outstanding action enter the action and days to completion, using zero for today. For a recorded review or exclusion cite supporting evidence or approved justification. Resolve the issue in the source process, verify effectiveness and add a new version. Keep multiple findings and detailed deadlines in the controlled action register and reference it here. The newest version controls the topic status and bell reminder. The owner reference does not assign permissions or send messages. The bell targets the authorised oversight roles. Use no personal details, results or sensitive incident descriptions in these fields.

Staff revisions retain the assignment, site, version and server timestamp. PostgreSQL protects assessment rows against update and deletion. Stale submissions require a fresh review. Only the demo session retains its own practice entries. Its dashboards therefore do not share assessments between roles.

## Technical checks and local choices

| Area | LIMS behaviour | Evidence required from AFA |
| --- | --- | --- |
| 4–5 | Site and assignment boundaries, independent analyst, reviewer and signer checks | Conflict safeguards, confidentiality, legal structure and authorised scope |
| 6 | Method and competence grants, lot validity, equipment status and calibration records | Provider scope, traceability chain, applicable calibration interval and return-to-use decisions |
| 7.1–7.4 | Sampling includes agreement review and plan or custody references. Receipt, decisions, transfers, retention and disposal keep their existing order. | Review capability and agreements before sampling. Verify original plan, exceptions, retention periods and disposal authority. |
| 7.5–7.7 | New analytical submissions require a reference for environmental and traceability records, uncertainty wording or a justified exclusion, a reporting basis and original evidence. | Validate methods, environmental records, uncertainty budgets, QC, proficiency testing and calculations. |
| 7.8 | Result-only submissions exclude statement fields. Conformity submissions require a specification, decision rule and wording. Review and release both require the work times to be in sequence and calibration to cover completion. Release requires one current matching approved scope. Each new certificate has its identifier and page number on every page and an end marker. | Confirm customer agreement or legal authority, wording, limits, uncertainty treatment, referrals and report layout. LIMS does not compute conformity. |
| 7.9–7.11 | Complaint review prompts, nonconformity and impact records, history and ICT assessments | Restricted complaint file, independent outcome, resumption authority, system validation and backup/restore evidence |
| 8 | Versioned implementation records, corrective action, audit and review prompts, management visibility | Controlled procedures, risk and improvement records, independent audits, meeting minutes, actions and follow-up |

As a conservative local policy for the current instrument-based workflow, assignment needs a satisfactory calibration with a reference and no reported malfunction. The calibration recorded by assignment must cover completion, treating the next due date as the first unavailable day in Nairobi. Check this policy against each equipment class before use. An initial schedule alone cannot demonstrate fitness.

## Upgrade and acceptance

Apply the migrations using the normal [backup and upgrade procedure](operations.md). Existing immutable records keep their original information. Missing fields are not inferred. A legacy result lacking the new evidence or calibration cannot be newly released. Refer it to Quality for documented review and a properly authorised repeat where appropriate. Existing issued PDFs remain unchanged. Approved result-only scopes use blank specification and decision rule fields. A statement requires a separate approved scope whose two fields exactly match the submitted wording. Do not alter historic scope versions.

Run the edition verification suite, the base Django tests and the four-role browser checks in the [assurance guide](assurance.md). These verify empty-state access, trigger installation, required fields, form mapping, workbook structure, role views and negative validation. Before operational approval, test authorised de-identified records in isolation for independent review, cross-site isolation, overlapping scopes, expired calibration, amendments and affected results, action history and alerts, complaint closure, restoration and reconciliation. Record sign-off by laboratory management, Quality and ICT. Never use the training preview for operational data.

## Audit Trail

Activity uses the assignment and site at the time of the event. Dates are inclusive in East Africa Time. Use the event number to correlate an alert with the protected log. The username shown is the current name for the recorded account. Individual staff accounts are essential for attribution.

| Assignment | Visible history |
| --- | --- |
| Supervisor and Quality | Own activity, site laboratory and intake events, site integrity alerts and submitted result versions |
| Management | Own activity and site integrity alerts with actor names, targets and results hidden |
| ICT | Own activity and site integrity alerts with account names but no case identifiers or result values |
| Other laboratory roles | Own assignment activity and alerts |
| Auditor | Existing case reconstruction within a current, unrevoked evidence grant |
| Client | No internal audit access |

The private demo shows session activity, practice samples and draft history. Practice entries clear on sign-out. The demo has no official results or file verification. Use the staff edition for operational investigations.

### Investigate an alert

1. Open the bell or **Audit Trail → Integrity alerts**. The bell lists the latest 30 site alerts for oversight roles. Older events remain searchable. Reading a notification does not close an investigation.
2. Record the event number, time and affected record. A blocked write can result from a stale worksheet. A failed check identifies the account requesting verification, which may differ from whoever changed or moved the file. Investigate before attributing intent.
3. Supervisors and Quality can follow the result link or search **Result history** by laboratory ID, sample ID or test. Compare the before and after fields, assignment reasons, review decisions, amendments and withdrawals. **Check integrity** compares the original evidence and any issued PDF to their recorded digests. New submissions also have a field fingerprint in the protected submission event. Older results have limited verification and are identified as such during a check.
4. Preserve the original files, database history and independent system logs. Follow the approved nonconforming work procedure, assess affected releases and document any necessary withdrawal, repeat or amendment. A blocked operation does not automatically recall previously distributed copies.

PostgreSQL rejects updates and deletes on submitted results and audit events. The application records blocked authenticated worksheet submissions and failed checks separately from the rolled-back operation. It stores recognised field names for an attempted overwrite without retaining the attempted values. Verification runs on access or request. It is not continuous storage monitoring. Keep independent, access-controlled database and storage logs and backups for investigation of direct changes or privileged access outside the application.
