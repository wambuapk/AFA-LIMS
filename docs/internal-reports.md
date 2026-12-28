# Role-based workspaces and activity reporting

## Sign-in

Use **Demo sign in** on the private Cloud tour or open `/demo/`. Choose Analyst, Supervisor, Director or ICT, then **Sign in**. **Show demo credentials** reveals the generated examples. Sign out between roles. Never enter a staff password or operational data on the demo. Its four examples are the only exception to the project's empty installation rule. The separate database has no laboratory transactions. Its activity summaries reflect the empty registers. Changes to laboratory records and credentials are blocked.

Staff use `/sign-in/` on the separate staff application. An individually assigned email at exactly **afa.go.ke**, an enabled account, a password, an enrolled authenticator and an active site assignment are required. ICT must verify mailbox ownership and authorisation before provisioning. There is no directory synchronisation or public registration. Store the same lowercase address as the username and email. For older usernames, verify and map both fields on the existing user before switching over, preserve the internal ID and check for collisions. A single current assignment opens automatically. Choose one if several are valid.

| Workspace | Starting view | Scope |
| --- | --- | --- |
| Laboratory | Analyst overview or supervisor queues | Assigned work, site analytics and scheduled summaries. Technical review and signing require separate authority. |
| Management | Director’s overview | Aggregate workload and trends for the selected laboratory. No individual results or case files. |
| ICT | ICT controls | View site assignments, revoke eligible roles with an approval reference, assist password resets, review privacy requests, check and retry report jobs. No analytics or signing. |

ICT recovery requires an identity check reference and the account holder’s authenticator code. Let the holder enter their own code and new password privately. Do not put credentials or personal details in references. Escalate administrator, multi-site and lost authenticator cases separately. Additional role grants and deployment access are separately controlled. [Operations](operations.md) covers first enrolment.

## Notifications

The bell shows the unread count for the current site assignment. It refreshes once a minute while the tab is visible and when you return to the tab. Polling does not extend the login timeout. Use **All**, **Unread** or **Needs attention**. The last filter includes overdue items, deadlines today and issues requiring attention, including those already read.

**Open** marks the notification as read and follows its authorised link. **Mark as read** and **Mark all as read** leave tasks, approvals, deadlines and holds unchanged. A changed deadline or higher urgency can trigger a fresh notification. Completed tasks leave the queue. For historical reports, use the scheduled report archive.

| Audience | Examples |
| --- | --- |
| Account holder | Assignment ending within 30 days, recent password changes and supervised reset events |
| Sampling, reception and supervision | Sampling drafts due within seven days, expected arrivals, reception decisions, assignment and correction queues |
| Laboratory staff with relevant authority | Worksheets, reviews, releases, corrective actions, low stock, expiry, equipment calibration or maintenance within 30 days, disposal review within seven days and holds |
| Analysts, supervisors and directors | Latest scheduled report of each type generated within the last 30 days |
| ICT | Staff assignments expiring within 30 days, privacy requests and reports still missing five minutes after their scheduled time |
| Authorised clients and auditors | Clarifications or available certificates for clients, expiring evidence access for auditors |

Notifications are in-app only. No email, SMS or device permission is needed. Each request rechecks access. The staff database stores read timestamps and opaque identifiers per assignment. Demo read status lasts only for the current session. Apply the staff database migration with the normal upgrade process before enabling the bell.

## Lab work

Open **Lab work** to see your queue. On the private demo, Analyst and Supervisor can explore the seven-stage laboratory workflow. Choose **Start sampling** to record the field sample and test type, then continue to physical receipt. Selecting an individual stage under **What gets recorded** opens an editable standalone draft with an [Excel download](laboratory-registers.md#editable-working-copies). Reopen a sample from **My practice samples** to continue or inspect the time-stamped history. The demo uses one test per entry. Use only authorised, de-identified training information. Sign-out or session expiry ends access to entries. The demo uses references for evidence, permits printing the final preview and never issues staff certificates or contributes practice entries to reports.

In the separate staff application each role sees actions within its current site and assignment. Saving a sample sends it directly to reception. For a consignment with several samples, save a draft, add distinct field IDs and choose **Send to reception**. Each sample carries one approved test type. The system does not yet support a panel of tests against a single physical sample ID.

| Stage | Staff record and controls |
| --- | --- |
| Sampling | The officer records the collection time in EAT, collection site, sampling officer reference, field ID, matrix, lot, seal, quantity, unit and condition. Include the plan or custody reference when available. Select the approved test type and enter the tracking details on the same form. **Save sampling for reception** registers the expected arrival. |
| Receipt | Reception records observed identifiers, seal, quantity, units, condition and location. Receipt generates the laboratory ID and starts custody history. |
| Acceptance | An independent supervisor records the decision and reason. Discrepancies require qualified acceptance or rejection. |
| Assignment | Select an authorised analyst, controlled method, instrument and released lot. Record the reason for a new or repeat assignment. Prior work stays linked. |
| Quality | Record the check and reason. A critical failure holds the run. A repeat uses a separate assignment. The worksheet displays the latest calibration recorded by assignment time, where available. This reference alone does not authorise use. |
| Analysis | Verify identifiers, attach original evidence and enter work times in EAT, observations, result, units, qualifier, calculation version and any exception reference. |
| Review | A separate reviewer checks the evidence, QC, units and qualifications. Record approval or return with a reason. |
| Publication | A separate authorised signatory confirms release against approved reporting scope. Permitted recipients can view or download the current PDF. Delivery is queued separately and remains unconfirmed until recorded. |
| Sample disposal | Check retention and holds in **Registers → Sample disposal**. Record the completed event with its evidence reference. |

### Step 7 · Sample disposal

Under FSL-SOP-010, Quality records the approved period in whole days by site, sample type (commodity or matrix) and test. Enter the authority reference. The SOP supplies no universal day counts. Matching ignores case and repeated spaces. Check the spelling against sampling records. Keep distinct conditions or contract exceptions on hold for review.

This implementation counts full days from the release timestamp of the current result. Confirm this starting point against the approved retention schedule before operational use. Period revisions are retained. For each release, the longest period in effect at or since release applies. The calculator previews the selected period only. A missing period or timestamp blocks confirmation. The demo has session-only periods and records, so use the calculator to preview multi-day intervals.

Supervisors review due entries. Analysts see samples within their current assignments. System checks cover receipt and run holds, eligibility, withdrawal, replacement and report impacts. The supervisor must separately confirm completion of all repeats and retention obligations, absence of complaints and investigations, and disposal by the waste officer. Enter the actual event time in EAT, the officer reference and the disposal record reference. Saving closes the sample to movement and further laboratory assignment. There is no automated disposal. Archived reports from before this feature retain their original metrics.

For acceptance testing, use an approved de-identified case, authorised staff assignments, active policy, released resources, scope and evidence. Verify accurate handoffs, correction history, independent approval, PDF content, access and withdrawal before operational use. This populated acceptance test remains pending.

## Laboratory workflow

Analysts land on **Overview**. The counts cover worksheets visible under the current assignment and competence grants. Pending submissions can include held work. Open **My worksheets** for individual records and hold status. Analysts and supervisors can choose **Laboratory workflow** or select one of its seven stages on Overview. This guide highlights the current role and links to its work queue. It describes responsibilities without granting access to other roles or tracking a particular sample.

## Dashboard and archive

Open **Analytics** and select up to 366 days including both endpoints. The latest date is today in Nairobi. **Metrics** starts with all 15 selected. Use **Clear selection** to pick individual metrics, or **Select all** to include every metric, then press **Apply**. The breakdown, charts and downloads use your applied selection. CSV files include totals and one trend column per selected metric, grouped daily for up to 62 days and by calendar month for longer periods. A blank turnaround value means there were no eligible first issues. The PDF summarises the selected metrics. **Scheduled reports** lists completed snapshots by frequency. Choose **View report** to read saved figures online. **Back to scheduled reports** preserves the frequency filter and page. PDF and CSV downloads remain available on both screens. Viewing and downloading are audited separately. All downloads are internal. There is no external distribution.

Each event is counted on its own Nairobi date, from midnight up to the next midnight. Counts cover sampling registrations (one per submitted group), receipts, decisions, holds, submitted results, technical reviews, failed quality checks, certificate activity, recorded sample disposals and closed corrective actions. Issued totals include amendments. Mean turnaround uses elapsed hours between receipt and first issue for first issues in the period. A missing mean indicates no eligible records. A live range can include today and can change with late entries. Archive rows preserve the original figures. Investigate discrepancies against the source registers and follow the authorised correction process. These summaries have no certificate, release or clearance authority.

| 06:00 Africa/Nairobi (EAT) | Completed period |
| --- | --- |
| Monday to Friday | Previous calendar day. Monday covers Friday through Sunday. |
| Every Monday | Previous Monday through Sunday |
| First day of each month | Previous calendar month |
| 1 January, April, July and October | Previous three calendar months |
| 1 January and 1 July | Previous six calendar months |
| 1 July | Previous 1 July through 30 June |

Only the daily schedule skips weekends. Overlapping schedules produce independent summaries. The first run generates the latest due period of each frequency per approved active site, even if the registers are empty. Interpret any period predating data collection accordingly. Further runs catch up on missed periods. Per-site locking, a unique key and a database trigger protect completed snapshots from duplicate generation and in-place changes.

## Operating the worker

The local launcher runs the worker while open. For a managed installation use a supervised, continuously running service with the same authorised database and secrets as the staff app. Apply migrations first. Run `python manage.py report_worker --watch --settings=edition.settings`. Omit `--watch` for a single catch-up pass. The worker checks at startup and every minute, starting generation at the due time. Monitor job failures and check the actual generation time against the deadline. An offline host will delay availability. ICT can select **Retry missing reports** at the site. Repeated checks preserve existing rows.

For isolated training on Linux run `bash scripts/role-demo 127.0.0.1:3000` from an installed development checkout. To serve the private Cloud preview, set `LIMS_PREVIEW_HOST` to the assigned private preview hostname without scheme or path and use `0.0.0.0:3000` only behind that authenticated preview. Keep training isolated from staff networks and databases. The script uses its own loopback-free PostgreSQL socket, .local/role-demo storage, generated examples, dummy mail and a separate worker. Stop with Ctrl+C. Never publish the example credentials or include .local in release packages. See [assurance checks](assurance.md).

## Confidentiality and release review

The draft AFA-LAB-QM-001 v1.1 sections 4.2, 22.1 and 23.1 inform confidentiality, management review and information access. The draft FSL-SOP-MAN-001 v1.0 procedures 002, 035 and 036 inform role separation, independent report release and corrective action oversight. The dashboard covers events recorded in LIMS. Management must still review other evidence such as complaints, resources and external feedback. Obtain approved documents and validate the implemented definitions before relying on these figures.

Under Kenya’s Data Protection Act, 2019, confirm purpose, lawful basis, staff notices, retention and deletion decisions, access requests, breach response and any hosting or transfer safeguards with AFA's data protection officer. Assess whether a DPIA is required before live use. Dashboard and export events are logged. Reports exclude names, emails, case identifiers, readings and free text. Small counts and narrow periods may still reveal individuals. Restrict access and redistribution, use approved encrypted storage, and review any further disclosure. Apply an approved retention process to local files, access logs, archives and backups. The software does not establish legal compliance by itself.
