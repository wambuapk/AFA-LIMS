# Malaba LIMS release and operations guide

## What is running

The online workspace on port 3000 serves the interactive tour through the owner's authenticated Cloud HTTPS preview. The root tour is static. The optional [role demo](internal-reports.md) at /demo/ uses a dedicated training database and generated examples. It refreshes when the source changes and offers a manual refresh after typing. Only generated preview HTML is eligible for private revalidation. Live staff pages, errors and exports use no-store. Keep development records out of the tour.

The isolated staging application uses loopback port 9030, a separate peer-only PostgreSQL cluster, a separate secret, cookie names, media storage and a dummy email backend. It starts empty. The desktop edition uses loopback port 9020. Keep these services separate. They use development servers. They are unsuitable for production traffic.

After a Cloud restart, first check for existing listeners. Run these in separate terminals from the project root as needed with an installed Python 3.12 environment. Do not start duplicates.

```sh
bash scripts/role-demo 127.0.0.1:3000
bash scripts/stage
python scripts/monitor.py preview stage --interval 60
```

For the private Cloud link, use the assigned hostname as LIMS_PREVIEW_HOST and the Cloud listen address as described in [internal reports](internal-reports.md). For the static tour alone use `.venv/bin/python edition/scripts/preview.py` instead of the demo process. Stop each foreground process with Control+C. If staging exited uncleanly, confirm its own process state before restarting. Never remove a database lock or data directory to make startup succeed. Cloud preview restarts are manual on this environment.

## Access and privacy

The only anonymous application pages are the tour, login, help, privacy notice, crawler instructions and a minimal readiness check. Readiness checks the database without returning internals. Other endpoints require a verified signed-in user. Assignment selection and sign-out have their own checks. Every business endpoint needs an explicit assignment guard. Record access still depends on role, scope, site and individual grants. Reject unclassified views by default. The middleware also rejects unsupported methods. State changes use CSRF protection and existing assignment-context checks.

The shared PostgreSQL sign-in limits are eight attempts per account and thirty per direct peer per fixed five-minute window. Password changes and account requests share an eight-attempt per-user window. Attempt counters include successful submissions. Keys are window-specific HMACs and expire logically at the boundary. Subsequent sign-in traffic removes expired rows. Requests receive HTTP 429 with Retry-After when throttled. Confirm limit suitability for shared networks with ICT. A reverse proxy must enforce its own trusted source limits before deployment. Untrusted forwarded addresses do not affect the counters.

Use **My account** for a password change. For an eligible single-site account, use **ICT controls → Assisted reset** after an ICT identity check and with the holder’s authenticator. Refer privileged or multi-site accounts to the approved administrator recovery process. Keep one-time codes and passwords out of command arguments and logs. A lost authenticator requires separately approved re-enrolment. No self-service email reset or email-based identity verification is active.

Closure and data review requests are recorded in the protected event history. Assigned ICT users can see requests at their site. Fulfilment, identity verification, deactivation, legal holds, erasure of eligible personal data and notification must follow the approved privacy process. The current interface does not erase evidence or automatically disable accounts. The privacy notice and terms are drafts for owner review. Only essential staff cookies are used. Reassess consent before enabling optional tracking.

## CI, staging and release gate

The workflow in .github/workflows/assurance.yml is ready for repository review. It triggers on pull requests, pushes to main or manual dispatch once installed on GitHub. It uses read-only repository access, cancels superseded runs, enforces an 18-minute job timeout and retains successful development artifacts for five days. Separate Windows, macOS and Linux jobs check initial setup and restart. The isolated Linux runner builds a cross-platform ZIP, extracts it, starts staging and the tour, and runs checks against the extracted project, including Chromium, Firefox and WebKit browser checks. The dependency audit blocks artifact upload on known findings. There is no production deployment. Dependabot configuration checks Python and GitHub Actions weekly when enabled. GitHub execution and billable resources have not been activated here.

Before release, confirm the exact commit and dependency lock, check CI and review advisories. Use the approved-data restrictions in [operations](operations.md). Obtain witnessed acceptance and test the previous release against the intended rollback schema. Preserve approved versioned deployment artifacts outside ephemeral runners.

### Verification from a fresh source checkout

Use an unprivileged account. Review the scripts first. GnuPG and PostgreSQL tooling from the pinned development environment are used for the empty recovery drill. The checks operate on private local databases only.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pip check
.venv/bin/python scripts/check_secrets.py
bash scripts/db
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/python manage.py test
.venv/bin/python manage.py test edition.verification --settings=edition.settings
bash scripts/restore_check
```

For browser checks, use the running tour and isolated stage. Install the checking tools separately from the application.

```sh
python3.12 -m venv .local/tools
.local/tools/bin/pip install pip-audit==2.10.1 playwright==1.62.0
.local/tools/bin/playwright install chromium
npm install --prefix .local/assurance --ignore-scripts axe-core@4.14.1
.venv/bin/python edition/scripts/build.py .local/tour.html
python3 scripts/smoke.py
.local/tools/bin/python edition/scripts/browser.py .local/tour.html http://127.0.0.1:9030/ --bundled
.local/tools/bin/python edition/scripts/acceptance.py
.local/tools/bin/python edition/scripts/demo_check.py 3000
.venv/bin/python -m pip freeze > .local/installed.txt
.local/tools/bin/pip-audit -r .local/installed.txt --no-deps --disable-pip
```

For an isolated role demo launched with a configured preview hostname, run `LIMS_PREVIEW_HOST=your-preview-hostname python edition/scripts/preview_check.py 3000` with the same hostname you used at launch. It sends local requests with the preview and container host values, checks rejection of an unrelated origin and signs the training director in and out. The browser test also follows **Demo sign in** from the tour. Only the environment owner can check the final hosted link through their signed-in browser.

## Monitoring and incident handling

The monitor checks target content and status with a six-second socket timeout. It labels responses slower than 1.5 seconds as slow. Probe transitions write local alerts and recoveries to .local/monitor/alerts.jsonl and standard error. Probe logs rotate after about 1 MB with one previous copy. This monitor shares the host. It cannot detect a complete host outage from outside. Arrange an independent availability probe and approved on-call delivery before production.

Django emits request reference, service name, status and elapsed milliseconds to standard error. Exceptions include the exception class and request reference. Staff pages show the reference on unexpected failures. HTTP 5xx, 429 and slow responses are logged at elevated severity. Do not enable debug traces or capture form fields, raw paths, headers or attachments. Staging logs are local to .local/staging. Review access, retention and external collection with ICT. The analytics command summarises up to the last 10,000 log lines excluding readiness probes. The output describes web traffic, never sample volumes.

```sh
python3 scripts/monitor.py preview stage
python3 scripts/monitor.py --summary .local/staging/http.log
```

## Recovery and rollback

The empty-development drill refuses populated operational tables. It creates a PostgreSQL archive, encrypts with a generated key, decrypts into a fresh socket-only cluster and compares logical dumps including sequences, data and schema, then checks migrations. By default temporary files are destroyed. To keep the verified ciphertext, set LIMS_RECOVERY_DIR to an owner-only absolute directory outside the project and run `bash scripts/restore_check --retain`. Match the private .key by basename to .local/backups/*.gpg. Never package or upload the keys. Keeping key and backup on the same machine is only a local drill. No off-site backup, attachment recovery or scheduled production backup is implied.

1. Pause writes and outbound delivery on a bad release. Preserve evidence, error references, current files and the failed version. Identify the last verified release and migration boundary.
2. Restore the earlier application in a separate isolated directory. Use an approved compatible database or restore a verified, consistent snapshot including private files, roles and keys into a separate cluster. Keep the original intact.
3. Run migration checks, readiness, access, report-hash, queue, audit and attachment reconciliation. Account for every write since the snapshot under dual control. Never blindly reverse migrations or overwrite records.
4. Obtain owner sign-off, switch traffic, confirm health and access, and monitor errors before reopening delivery. If any check fails, leave the service isolated and escalate to ICT. See [operations](operations.md) for remaining recovery gates.

## Recorded evidence and open decisions

| Area | Evidence from this Cloud workspace |
| --- | --- |
| Access and regression | 19 edition checks passed, including shared tests. 10 original compatibility tests passed separately. GET and POST checked across all 46 named edition routes. No authorised staff accounts or real case fixtures were created. |
| Browser | Chromium emulated desktop, iPhone 13, iPad Mini and Pixel 7. Seven screens per profile passed the selected axe-core A/AA rules and horizontal overflow checks. Separate keyboard, offline and blank form tests passed. Real Safari, physical devices, assistive technology and witnessed workflows remain pending. |
| Bandwidth | With 500 kbps down, 128 kbps up and 400 ms emulated latency, one cold preview loaded 134,088 compressed bytes and reached DOMContentLoaded in 2.83 seconds. No throughput or production service-level claim. |
| Backup and monitoring | Encrypted empty-database recovery passed before and after the throttle migration. The monitor detected an intentional staging stop and recovery. No Mac, live records or production infrastructure were touched. |
| Supply chain | pip check passed. pip-audit found CVE-2026-137940 in Pillow 13.0.0 with no published fix at audit time. No use of the affected ImageMath operations was found. Treat as an open release gate and recheck for a patched release. npm audit reported no known issues in the asset and accessibility tool manifests. Audit bundled PostgreSQL and OS binaries separately before production. The worktree pattern scan found no candidate secrets. No credentials were rotated. |
| Publication | Private pages use noindex and disallow crawling. No public sitemap, structured record data, share image or tracking cookies. The application already has a favicon and local assets. It has no language model calls, token budget or prompt ingestion. Model-specific controls are inapplicable. |
| Ownership | Custom domain, production TLS, DNS records, SPF, DKIM, DMARC, verified email, external alerts and hard billing limits need the relevant owner, host and provider settings. The preview uses Cloud HTTPS. Local development remains HTTP on loopback. CI timeouts limit job duration only. |
| Pending laboratory evidence | See [verification](verification.md) for AT-01 through AT-08. Live roles, successful password recovery, cross-site separation, complete cases, release, data retention, concurrent load and restoration of protected files need approved evidence and witnesses. |
