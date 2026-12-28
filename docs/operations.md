# Controlled setup and handover

## Provisioning boundary

Development, evidence testing and production need independent databases, keys, storage, hostnames and permission sets. Do not transfer production identities or identifiable records to this checkout. Installation does not create users. ICT must first approve identity provisioning, MFA recovery and account lifecycle. No public registration endpoint exists. An authorised provisioning process must bind a named Django identity to a confirmed django-otp TOTP device, a signed Site approval and time-limited Assignment with documented authority. Restrict the catalogue-owner flag to the designated quality owner. Use a separate grant for each role. The current middleware requires MFA even on local access. A superuser flag supplies no assignment.

Only activate Malaba after its owner signs off. For Policy supply a site, immutable version, approval evidence, effective instant and independently verified lists of services and physical storage locations. The latest applicable version is used for new drafts. A change blocks submission of a stale draft. Submitted work retains its policy. An approved migration process and retrospective policy validation are outstanding. Do not activate from an HS mapping. Resource approvals, scientific task grants and ReportingScope require separate controlled provisioning. Default resource state is unknown. Never directly edit evidence rows to make a check pass.

## Approved catalogue import

1. Obtain the approved master, reference, version and authorisation for isolated use. Verify the source against the issuing owner's checksum and retain the original in AFA-controlled storage. Confirm that superseding editions and discrepancies have been reconciled. No remote fetch occurs.
2. Review the **provisional** UTF-8 CSV interchange with the owner. This is not a claim about Google Sheet columns. Preserve exact text and never convert identifiers to numbers. Required headings in order are
   `eac,kenya,commodity,form,scheme,valid_from,valid_until,verification`.
   Use eight ASCII digits for EAC and ten for Kenya. Provide both codes only when verified together, never pad or infer a missing code. Use ISO calendar dates. The end date alone may be blank. Keep unmapped rows under source-owner review outside publication. Upload limit is 5 MiB.
3. Under Quality → Commodity catalogue provide source and version, stage once and inspect the SHA-256 digest, officer, timestamp, count and errors. Any invalid row prevents staging usable mappings. Exact duplicate files are refused. Retain failed batches. Prepare a corrected, authorised edition at source. Do not fabricate a second file to bypass deduplication.
4. Reconcile counts, effective periods, overlapping mappings and historical changes against the signed original. A different authorised quality owner records evidence and approves internal publication. This does not open a service, imply accreditation, publish externally or retroactively change work. No import of operational cases is authorised here.

## Recovery and rollback

The local drill refuses populated operational tables. It takes a PostgreSQL custom dump, encrypts it with GnuPG AES-256 using an ephemeral key, decrypts to a separate peer-authenticated Unix-socket-only cluster, compares schema dumps and checks migration state. It destroys its own temporary artifacts. It is not an ongoing backup service. For any approved data, ICT must arrange key separation, encrypted storage snapshots including protected attachments, database and WAL, tested retention and deletion, restore authorisation and drill witnesses. Validate hashes, case counts, identities, outstanding outbox work, audit continuity and RTO/RPO before reopening. Keep outbound routes isolated throughout.

Before an upgrade quiesce writes and external delivery, preserve versioned application and consistent encrypted data backups, and review `manage.py migrate --plan`. For rollback isolate the failed instance, restore the prior compatible release plus matching database and private files in isolation, rerun checks, reconcile changes since the snapshot under dual control and obtain owner approval before switching. Do not run destructive reverse migrations on operational records. During outages secure signed paper records, keep actual event times distinct from reconciliation times, reconcile conflicts under dual review and never reconstruct events from estimates. A reconciliation UI remains pending.

## Standards and interfaces for owner review

| Control | Proposed mapping and remaining validation |
|---|---|
| Competence, equipment, traceability and providers | ISO/IEC 17025:2017 clauses 6.2–6.6. Verify matrix-specific evidence, calibration chains, uncertainty, provider approval and return to use. |
| Request, custody and technical records | Clauses 7.1–7.5. Confirm collection authority, receipt exceptions, transfers, storage, sample integrity and reconstruction. |
| Results, QC and reporting | Clauses 7.6–7.8 and 7.10–7.11. Validate approved calculations, impact holds, decision rules, issue, amendments and system controls. |
| Complaints, documents, CAPA, audit and management | Clauses 7.9 and 8.3–8.9. Approve templates, retention, effectiveness evidence and review. |
| Kenya Data Protection Act, 2019 | Privacy officer to assess purpose limitation, lawful basis, minimisation, data subject rights, DPIA, access logs, security, retention, breach handling and transfers. Confirm SEC-01–04 text. This is not a compliance finding. |

Each interface has a separate disabled capability. No protocol version is approved. AFIIS owns regulatory references and decisions. LIMS owns receipt and laboratory report versions. IMIS data ownership awaits agreement. Instrument owners must supply original files, units, mappings, corrections and provenance. Consignment-source owners must define authoritative identifiers and revisions. For each adapter require a versioned contract, authentication, field and unit validation, authorised matching, stable source and revision keys, duplicate protection, conflict quarantine, ordered retries, reconciliation and a named error owner. No endpoints or message schemas are assumed. No transport, queue consumer or automatic reporting of imported results is enabled.


## First account on an empty local installation

Only an authorised operator may run this utility on a new, empty development installation. Leave LIMS running. In the same installed folder, open Setup-Malaba.cmd on Windows or Setup-Malaba.command on macOS. Alternatively, in a second terminal run `py -3.12 launch.py setup` on Windows or `python3.12 launch.py setup` on Linux or macOS. The enrolment window requires Tk and a graphical desktop. No administrator password is needed.

Enter your individually assigned @afa.go.ke email address, a new password and your approved role. Enter the end of the current authorisation as YYYY-MM-DD HH:MM in Africa/Nairobi. Supply the real site and role approval references for local use. If either is missing, cancel and obtain it from the relevant owner. The operator verifies the documentation outside LIMS. The tool records an attestation and has no connection to the AFA identity directory. It must never be deployed as an operational identity approval system.

Scan the private QR with the approved authenticator. Do not save or share the QR or any code. Enter the current six digits into the setup window within five minutes. After successful confirmation, wait for a different code before signing in. If cancelled before saving, remove the unconfirmed entry from the phone and restart setup. Do not remove a confirmed entry. Protect the local database and its backups as they contain the authenticator secret.

This one-time action activates Malaba locally and records the individual account, confirmed device, one time-limited assignment and audit entries together. No site policy, service, scientific grant, catalogue ownership, administrative permission or client activation is created. The tool refuses an existing installation with users, sites or operational records. For recovery or additional accounts contact ICT. Do not delete records to repeat setup.
