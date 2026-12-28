# Malaba LIMS · Local edition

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

## Use a browser on any device

Open the approved laboratory URL in a current browser such as Chrome, Edge, Firefox or Safari. Windows, macOS, Linux, ChromeOS, Android and iOS clients only need a browser and network access to the server. Use Search on a touchscreen, Ctrl+K on a PC or Command+K on a Mac. One approved hosted server would keep staff on the same version and database. The current private online link is a preview only.

On a desktop, open **Malaba-LIMS.html** to explore offline. The preview has no backend connection, passwords, real data or submission. Leave sensitive fields blank. It forgets entries when you leave each walkthrough. Counts describe only empty preview lists.

## Plan staff roles

In the preview, open **Management → Staff roles**. **By designation** maps the 11 job descriptions from Career Guidelines §2.14 (Appendices A and B) to suggested starting roles. Filter by track and grade. Select a role to focus its roster fields. The suggestions in `edition/qa_roles.py` are advisory and grant no permissions. AFA grade, qualifications and title alone cannot establish active competence, review, signing or deputy authority.

In **Roster plan**, refer to one row per person on a separate, approved roster. Enter only row numbers for primary and deputy duties. Check the warnings about independent receipt decisions, technical review and signing. Print the draft before leaving if needed and treat it as confidential. The page does not save entries, create accounts or grant access. Live eligibility still depends on current site assignments, competence and delegated authority.

## Run the local development application

Extract **Malaba-LIMS.zip** into a private, writable folder outside shared or synchronised storage. Install Python 3.12 with pip, venv and Tk support. The first run needs internet access. Use a standard user account. Do not transfer .venv or the PostgreSQL data folder between operating systems.

| Computer | Start in the extracted Malaba-LIMS folder | First account, if authorised |
| --- | --- | --- |
| Windows x64 | Double-click **Open LIMS.cmd** or run `py -3.12 launch.py` | **Setup-Malaba.cmd** |
| macOS, Intel or Apple silicon | **Open LIMS.command** or run `bash "Open LIMS.command"` | **Setup-Malaba.command** |
| Linux x86-64 with glibc | Run `sh "Open LIMS.sh"` or `python3.12 launch.py` | `python3.12 launch.py setup` |

Keep the terminal open. The launcher opens your default browser at http://127.0.0.1:9020/. If needed, open that address manually. **Staff sign in** leads to the local account page. There are no default credentials. See [first-account controls](docs/operations.md) before using setup. Every installation has its own database. Other devices cannot connect to this loopback address.

Press Ctrl+C to stop the web server. To stop the private database, run `py -3.12 launch.py stop` on Windows or `python3.12 launch.py stop` on macOS or Linux. Start again in the same folder. Keep the private .local folder and its keys together. Never share an installed folder.

On Windows, use a short folder under your local user profile. PostgreSQL listens on 127.0.0.1 port 55432 and requires a generated password with SCRAM authentication. On macOS and Linux the database uses a private Unix domain socket. If startup fails, check .local/server.log and avoid deleting the database or lock files. Use `launch.py check` only on a new empty installation to check migrations and enrolment safeguards without creating a user.

## Scope

This is development software. Do not use identifiable production records, issue official reports or make clearance decisions. No external delivery, eCitizen login or live integrations. The draft specification, signed HS master, official identity assets and reviewed Kiswahili are pending. See docs for permissions, outstanding gates, test evidence and a description of the underlying Django modules.

The new interface is in edition/. Launch with edition.settings. The original config.settings remains the compatibility configuration. Use separate authorised provisioning for site policies, additional users, competence grants and reporting scope. All preview checklists are informal preparation aids.

See [the local edition walkthrough and verification](docs/local-edition.md) for the tested scope and pending checks.
