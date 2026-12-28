# Malaba LIMS · Local edition verification

The new workspace replaces the portal and staff navigation while retaining the original schema, migrations, policy checks and laboratory services. It runs with edition.settings and an independent installation directory. See the underlying [traceability](design.md), [pending acceptance checks](verification.md) and [operations](operations.md). Older browser results refer to the earlier portal.

## Start with empty registers

Open Malaba-LIMS.html in a current desktop browser. Select **Start sampling**, continue with blank fields and review the form. Choose **Finish preview**. Select **Samples** and compare Expected, Received and Discrepancies. Open **Receive a sample**, mark preparation checks, reset and return to Overview. Use **View workflow** for the seven stages from sampling to sample disposal and **Reports** for version and dispatch states. Use Command K or Control K to find services. A standalone preview has no login, network connection or database. The counts refer exclusively to the empty registers in this tour.

Use the full installation for authorised staff work. New staff pages include an assignment-specific intake queue with due dates and priorities, reception label lookup, a chronological case history, current and previous report searches, and separate quality registers. A label lookup is restricted to reception and does not change custody. The existing movement form requires another scan and records the action. For requesting officers the work list includes submitted samples for tracking, including completed items. On hold is limited to unresolved receipt differences. The quality registers track evidence, validity and release status. Full stock movements and calibration scheduling remain open.

## Verification matrix

Release tested on Linux x86-64 with Python 3.12, Django 5.2.20, local PostgreSQL and Chromium. No authorised case records or staff identities were available. The test installation used a dedicated writable home directory.

| Requirement | Evidence and expected behaviour | Result |
| --- | --- | --- |
| AT-01, AT-07 | Launch the extracted ZIP from a long path with spaces, initialise the socket and migrate an empty database. Reopen without reinitialisation. Run the local enrolment utility via launch.py check. | Passed on Linux. Native Windows and macOS startup, interactive enrolment and default browser launch still need device verification. |
| W01–W03, AT-01, AT-07 | Run edition.verification. Empty landing page requires no queries, no default accounts, protected routes require login, blank sign-in rejected, no cache and no unsupported endpoints. | 19 checks passed, including the shared regression checks for AT-02 through AT-06. No record-dependent scenario exercised. |
| AT-01, AT-07 | Load the self-contained HTML source into offline Chromium. Navigate empty registers, blank form steps, search, filters, preparation checklists and dialogs. Check dashboard widths 320, 390, 683, 785, 1090 and 1440 CSS pixels. Test the running login form at four widths, error focus and offline warning. | Passed after addressing search aliases and a missing browser icon. Local file navigation was disabled in the test browser. HTML was loaded from the built file into the browser test page. Screen-reader and manual accessibility acceptance remain pending. |
| AT-02 to AT-05 | Witness custody, scoped label lookup, chronology, QC holds, review, issue, amendment and reconciliation across role registers. | Pending approved de-identified genuine cases, assignments and independent witnesses. |
| AT-06 to AT-08 | Verify recovery, privacy, service integrations, concurrent load and throughput at approved volume. | Pending. No production, security, compliance, integration or performance acceptance. |

The original 10-test compatibility suite also passed separately. Its checks overlap with the new suite. Both use isolated PostgreSQL test databases. Do not create artificial records to complete the remaining checks.

## Reproduction for maintainers

From a development checkout with a private test database and PGHOST set to the private socket directory, run these checks. Keep the packaged server running when using the browser check. Playwright and Chromium are optional test tools.

```sh
.venv/bin/python manage.py check --settings=edition.settings
.venv/bin/python manage.py makemigrations --check --dry-run --settings=edition.settings
.venv/bin/python manage.py test edition.verification --settings=edition.settings
.venv/bin/python manage.py test
python edition/scripts/browser.py Malaba-LIMS.html http://127.0.0.1:9020/
```
