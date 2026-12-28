# AFA Laboratory Information Management System

See the [release and operations guide](docs/assurance.md) for CI, staging, account controls, browser tests, monitoring, backup and rollback. The current Python dependency advisory blocks artifact promotion.

## Audit Trail

Sign in and open **Audit Trail**. Search by action or use **#** followed by an event number. Supervisors and Quality can open **Result history**, find a lab ID, compare submissions and select **Check integrity**. Use **Integrity alerts** to investigate blocked submissions and failed checks. See [audit access and investigation](docs/quality-controls.md#audit-trail) for scope and limitations.

## Quality Reviews

Sign in and select **Quality Reviews**. Open a topic to find relevant forms or download a checklist. Supervisors and Quality can record assessments. See [scope, controls and acceptance checks](docs/quality-controls.md) before reviewing the register or upgrading.

## Notifications

After sign-in, select the **bell** beside the theme switch or **My account → Notifications**. Open a reminder to see its record, or use **Needs attention** for issues that need action. See [notification scope and timing](docs/internal-reports.md#notifications).

## Lab work

In the private online demo, choose **Analyst** or **Supervisor**, then **Lab work → Start sampling**. Practice entries last for the current session only. See [sampling through disposal](docs/internal-reports.md#lab-work) for data entry, staff responsibilities and release checks. Open **Registers → Sample disposal** to check retention by sample type and test.

## Laboratory registers

Choose **Register guide → Fill online** to save and revise working copies. Download an individual Excel workbook or the complete ZIP for offline entry. See [editable working copies](docs/laboratory-registers.md#editable-working-copies).

See [the register guide](docs/laboratory-registers.md) for samples, equipment, calibration and service records, material lots, stock movements and the index of controlled records.

## Role-based sign-in and reports

See [internal reports and access](docs/internal-reports.md) for the private online demo, AFA email sign-in, the three workspaces, Nairobi reporting calendar and privacy controls.

## New local workspace

See [the new workspace](edition/README.md) and [local edition verification](docs/local-edition.md). Staff clients use a modern web browser. The cloud tour is separate from the actual staff system. The local development edition uses Python 3.12 and PostgreSQL. Its browser interface runs on loopback port 9020. In a fresh folder run `py -3.12 launch.py` on Windows or `python3.12 launch.py` on macOS and Linux. Build Malaba-LIMS.zip with `.venv/bin/python edition/scripts/package.py ../` from a Linux or macOS checkout. The standalone preview can also be rebuilt with `.venv/bin/python edition/scripts/build.py ../Malaba-LIMS.html`.

## Original compatibility configuration

Malaba Laboratory development increment R0. **Operational acceptance blocked.** No approved accounts, operational data, methods, templates, scope, service mappings or public interfaces are included. Malaba is the default text on the entry page. A site still needs signed approval, a published policy and current assignments before staff can work. Other sites must stay disabled pending separate scope, staffing and access approval.

Read [design and traceability](docs/design.md), [validation results and pending evidence](docs/verification.md) and [operations and import guide](docs/operations.md). This checkout is application source. The cloud configuration originally referenced an empty GitHub repository. This work has not been pushed, published or deployed.

## Local development

Tested with Python 3.12 on Linux x86-64. Use a non-root account. The local helper installs no OS services. The packaged PostgreSQL 16.2 binary is for disposable development only. For other environments use an ICT-maintained, patched PostgreSQL server, PGHOST, PGDATABASE, PGUSER and PGPORT with libpq authentication and a securely injected DJANGO_SECRET_KEY. Never expose the development server or use the local database owner as an application principal outside isolation.

```bash
cd /workspace/AFA-LIMS
python -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
scripts/db
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py check
.venv/bin/python manage.py test
.venv/bin/python manage.py runserver 127.0.0.1:9000 --insecure --noreload
```

The runserver flag serves local static assets while Django debug is off. Do not use it for deployment. Restart after changes. Stop the web process before running `scripts/db stop`. Run `scripts/db` again after a machine restart. With the server running, use `python scripts/browser_check.py` in a Python environment with Playwright and Chromium. Run `scripts/restore_check` with GnuPG installed only on the empty helper database. No persistent credentials are required for either check.

## Empty walkthrough

1. Open the local root in the isolated workstation. Check the Malaba text, help, privacy guidance and keyboard skip link. Submit the blank form to inspect linked validation errors. A direct request to a protected register must require authentication. There is no anonymous navigation to cases, no admin override and no demo login.
2. Stop at sign-in without approved named accounts and multifactor enrolment. Empty template checks run in the test suite without impersonating an officer. Do not seed data to open a page.
3. When authorised in a separate isolated environment, choose a current site and role. Reception → Physically received should say “No samples received yet”. Expected arrivals and unresolved discrepancies are separate lists. Search and clear filters. Reports stay empty until authorised issue. An unavailable database must never look like a count of zero.
4. Only with approved evidence, record sampling, select the approved test type and save for reception. Confirm the sample appears as expected. At physical arrival, record independently observed values, storage and custody. Review differences as a separately authorised supervisor. Request the same label again to check its identity. Scan with a keyboard-wedge reader or enter the opaque UUID. Verify a move by re-opening the timeline.
5. After approval of all science controls, allocate accepted work using valid competence and resource records. Check a run, submit a protected raw file and observation, review independently, then inspect the signatory queue. A missing scope blocks issue. Follow the verification plan before trusting any outcome. Dispatch is an inert database outbox. LIMS never decides border clearance.
