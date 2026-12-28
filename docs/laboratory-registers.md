# Laboratory registers

Open **Registers** in the signed-in sidebar. On a phone use the navigation button first. Choose **Register guide** to open **Forms and registers**. Each register also has a **Fill online** link.

## Editable working copies

- **Fill online** opens an unsigned draft. A partial entry can be saved with at least one field. Reopen it under **My saved drafts**, use **Save changes** with a reason and inspect **Revision history**. Use **New entry** for another row.
- Staff drafts belong to one site and assignment. Each save creates a new version and audit event. Reload if the form has been revised in another tab. Drafts do not affect stock balances, sample custody, approvals, reports or analytics.
- In the isolated demo only, Analyst and Supervisor drafts are private to the current sign-in, with a limit of 100 saves. Use approved de-identified information only. Download before signing out or the 15-minute session expires.
- **Blank Excel** downloads an editable .xlsx file. **Download all blank forms (ZIP)** includes 21 forms based on the supplied index, three additional register templates and nine lab work forms across seven stages. **Download saved draft** fills in the Form tab from the latest saved version. The Register tab provides blank rows for repeated entries. Entries on the two tabs are independent. Keep files in approved storage, use EAT and check your device clock. Transfer completed copies manually for verification. There is no automatic upload or signing.
- The templates are administrative working copies. Sensitive incidents, personnel, technical procedures and signed evidence use references to controlled originals. The original manuals remain drafts.
- Quality can review a saved equipment, calibration, lot, movement or index draft for posting. Choose linked equipment and lots again. The official form applies its normal validation and permissions. Other drafts remain standalone. Quality can start a revision or adjustment from the original row. Give a reason. Resource replacements require their own release. Correct stock amounts with a separate adjustment. Original records remain available and holds stay in effect.

## How to use the catalogue

- **Samples** shows an analyst’s assigned samples and links to worksheets. A supervisor opens the existing reception register, including arrival and discrepancy queues. These use the original intake records.
- **Equipment** identifies an asset by site, equipment ID and register revision. Quality can register an asset or complete the profile of an existing equipment resource. The original version, evidence, validity and release state are preserved when a profile is added.
- **Calibration & service** links dated calibration, intermediate check, maintenance, repair, breakdown and environmental excursion entries to a specific asset revision. Enter the report reference and date. The recorded staff assignment and time are automatic. A fault, reported malfunction or unresolved outcome invokes the existing quarantine process for that resource and linked work. A subsequent satisfactory entry does not lift a hold.
- **Reagents & stock** lists items by lot and location. Record the supplier, grade where relevant, unit, low stock threshold, expiry or retest deadline and document references. Use the filters for low balances and approaching or passed deadlines. An incomplete legacy profile has an unknown balance.
- **Stock movements** records a separate initial receipt. Receipts and increases add quantity. Issues, decreases and disposal reduce it. First opening changes no quantity and can be recorded once. Always use the lot’s unit. An incorrect quantity requires a new adjustment with a unique reference and a reason. Stock is calculated from the ledger. No quantities are inferred from worksheets.
- **Methods & SOPs** shows existing site resource versions. Use the Quality resource screen for controlled versions.
- **Register guide** maps all 21 supplied blank forms. In the demo choose **Fill online** beside Controlled record index. In the staff application, Quality can use **Record index** to locate controlled originals by form, ID, version, record date, archive reference and review date. Add a new revision for corrections. Use only approved opaque references. Keep signatures, personal details, incident reports, test data and originals in controlled storage.

## Source review and limits

| Draft or supplied form | Relevance | Follow-up before operational use |
| --- | --- | --- |
| AFA-LAB-QM-001 v1.1 §§7–8 and FSL-SOP-028 | Asset identity, traceability, calibration history, service dates, faults and external evidence | Verify certificate suitability, release authority, return-to-service decisions, independent review and audit signatures outside this catalogue. |
| AFA-LAB-QM-001 §8.1 and FSL-SOP-031, FSL-F-08 | Supplier, evidence, stock lot, opening, quantity and expiry | Separate purchasing approval, inspection and use release are required. Lot registration is not a preparation record. |
| QMS §10 and FSL-SOP-009, FSL-F-02 and FSL-F-03 | Sample identification, receipt, decision and custody | Authorised reception records remain the source. The analyst list omits customer identity. |
| FSL-SOP-010 | [Sample disposal](internal-reports.md#step-7--sample-disposal) | Type and test specific periods, retention checks and confirmed disposal. |
| FSL-SOP-029 and FSL-F-18 | Excursion references and stock disposal | Dedicated monitoring logs and waste manifests remain separate. |
| FSL-F-20 and remaining supplied forms | Controlled record references, version and review date | The index catalogues originals. It does not implement every form, approval, signature or technical procedure. See the in-app guide for coverage. |

The manuals are drafts. Neither their text nor the blank forms establish approved assets, inventory quantities, calibration settings or actual activity. No entries were imported. The two SOP-028 forms have distinct index keys. Keep the approved record and revision available for review.

## Controls and testing

Analysts and supervisors can read authorised site registers and edit their own working copies. Only Quality assignments can write catalogue entries or read the controlled record index. Directors and ICT have no direct register access. Sample visibility is checked separately. Resource creation starts unverified. Validity and release remain subject to existing controls. Due indicators are on-screen reminders, not outbound alerts or automatic approval decisions. Equipment dates come from the latest relevant log entry or the original planned date. A missing calibration history remains unknown. A due date alone cannot establish fitness for use.

Apply migrations with the application stopped before switching to the updated build. The register tables use PostgreSQL triggers against in-place changes and deletion. Review the approved retention and correction process before live use. The server locks assignments and the site inside each write transaction, and locks stock rows before checking available quantity. The audit event is committed with the change.

The automated checks cover the empty schema, protection triggers, role visibility, editable templates, blank workbook structure, search, filtering and the index keys. Witnessed tests with approved de-identified records are still needed for first receipt, concurrent issues, supplier duplicate references, adjustment reconciliation, a missed calibration, a quarantine affecting issued reports and cross-site isolation with populated records. Never seed a development installation with real operational records.
