# ScamShield final release verification

Verification completed on 7 December 2026. The starting archive was the Windows-verified Phase 4 application, SHA-256 `799327e3759f8c967a90e76fdf3d10126830f96aa432792303058ebc52bdaac2`. The final ZIP contains cumulative source, the original model artifacts, migrations, scripts, tests and deployment documentation. No production account, database or real user submission participated in the test runs.

## Executed checks

| Check | Observed result |
| --- | --- |
| Baseline | Phase 4 passed 106 backend tests, lint, type checking and production build. Its Chromium suite passed 17 of 19. The two failures involved an already-selected default theme and reloading before a preference save completed. The final tests exercise a real theme change and wait for the saved state. |
| Clean installation | Extracted the release to a fresh directory with spaces. Created a new Python 3.12.6 environment, installed pinned dependencies, ran pip check, generated private configuration, verified a backup, migrated an isolated PostgreSQL 18.7 database, reapplied the migration and checked for schema drift. |
| Backend | **127 pytest tests passed** against real PostgreSQL. Coverage includes all seven scanners, sessions, logout, password changes, account disablement, permissions, origin/CSRF enforcement, rate limits, malformed submissions, history ownership, expiration and erasure, image processing, feed freshness and moderation. |
| Frontend | TypeScript checking, ESLint, locked npm installation and Vite production build passed on Node 24.22.3. Production assets were checked for accidental inclusion of the test session secret and database password. |
| Browser | **21 Chromium scenarios passed** with one worker and zero retries. Tests use a served production build and real database. They cover account flows, all scanner entry points, retained/deleted reports, history filters, light/dark/system persistence, administrator actions and a member-to-moderator-to-withdrawal workflow. Selected screens also passed the included axe checks. |
| Layout | Tested mobile, tablet, desktop, a 1366×768 laptop sidebar and short-height navigation. Checked bounded document width, reachable administrative navigation, the seven launch links and the footer. Visually inspected the laptop dashboard and a 390-pixel-wide community reporting form. |
| Training | Two preprocessing tests passed. Rebuilt the URL and SMS models from the pinned UCI archives with the supplied training program. Both generated model hashes and held-out confusion matrices matched the shipped artifacts. |
| Application dependencies | pip-audit checked 56 pinned Python packages, including Windows-only and training dependencies, with zero advisories and zero skipped packages. npm audit reported zero vulnerabilities across the lockfile dependency set. These checks reflect the advisory databases available at verification time. |
| Windows compatibility | Resolved/downloaded the Windows x64 Python 3.12 wheel set, including the Windows-only dependencies. PowerShell 7.6.9 parsed the scripts. On Linux, the actual upgrade and start PowerShell scripts ran with Windows command-name/path adapters. They retained the source configuration byte for byte, wrote the backup, migrated, built, served Vite and FastAPI together, and stopped the server. |
| Archive | Checked the archive CRC, source inventory, original migrations, release model hashes, private configuration exclusions and absence of test secrets. Python environments, node_modules, compiled frontend output, uploads, training archives and database dumps are excluded. Source and lockfiles reproduce the build. |

## Upgrade and recovery rehearsal

The original Phase 4 code created one member and one administrator, two live sessions, a non-default preference, a real saved detection report with findings/evidence, and isolated fixtures for legacy community, moderation and indicator records. The final backup utility rejected an inconsistent database override before creating a dump. With the matching private configuration it created a custom-format PostgreSQL archive.

The archive restored successfully into a separate blank test database at revision `20261205_0002`. A complete original-column comparison covered **47 rows across 18 application tables**. Two concurrent migration commands completed, and Alembic reported a matching schema. All original rows survived, including the old detector catalogue. The only added catalogue records were the release’s permission, mapping and new detector versions. Both original cookies remained valid. The member’s saved report matched the entire pre-upgrade API response. The administrator could review the historical community record. Upgrade and restore rehearsals used disposable data, independent of a real laptop.

## Detection and moderation

| Exercise | Observed behaviour |
| --- | --- |
| Credential wording | Phase 4 flagged two ordinary warnings (“Don’t share your OTP with anyone” and “Do not ever send your password”). It missed a request for a one-time passcode and a second credential demand following a warning and “but”. The final contextual rules corrected those four cases. The regression checks include ordinary, Hindi and Telugu messages. |
| Saved reports | A visible scan can share a small list of finding codes by explicit choice. A foreign, wrong-channel or expired scan cannot be attached. Deleting the scan removes the link. Raw content and the reporter’s email are absent from the moderation response. |
| State and counts | Self-review and stale/replayed decisions were rejected. Review, publish, dismiss, reopen and withdrawal were exercised. Published totals changed with the decisions. They never created verified threat indicators. |
| Internet inputs | URL, email and QR checks used inert examples or controlled provider doubles. The application did not browse submitted sites. Tests covered missing/stale feeds, exact canonical matching, private destinations, failed provider checks and non-URL QR payloads. |
| Files and OCR | Actual OCR and QR decoding ran locally. Tests covered unreadable/corrupt inputs, MIME mismatch, dimensions, absent OCR and retention of redacted evidence. Debian Bookworm Tesseract 5.3.0 recognised printed English text. With the corresponding language selected, it also read one Hindi and one Telugu credential request and produced the expected finding. These examples are functional checks, not language-accuracy evaluations. |

The two independent held-out results were URL phishing **20,187 TN / 96 FP / 572 FN / 14,419 TP**, and English SMS spam **683 TN / 2 FP / 10 FN / 82 TP**. The statistical models are unchanged. Pipeline 4.0.0 identifies the new rule behaviour, and legacy reports continue to display their recorded version. See [model methodology and reproduction](MODELS.md).

## Runtime and deployment rehearsal

An isolated PostgreSQL 18.7 server required certificate-verified TLS. Using a separate, non-superuser database owner, the production operator commands created two checked backups, applied the migrations and grants twice, set a runtime password and provisioned an administrator. A wrong certificate hostname was rejected. The restricted login failed attempts to create a table, modify permission data, delete audit records or directly provision an administrator.

The production entry point served the compiled client and API through a local HTTPS reverse proxy on the configured port. The real restricted login passed readiness. Registration produced a Secure, HttpOnly, host-prefixed cookie. The server enforced Host validation, HSTS and CSP, stored a scan, completed a moderated report, decoded a real QR and processed a screenshot. The operator cleanup command also ran successfully.

The Dockerfile was parsed, the Render YAML was loaded, and the build-context filter was exercised against actual source paths and excluded private paths. The resulting frontend context built cleanly. A separate runtime tree used the Dockerfile’s application layout, a runtime-only binary-wheel installation, and the specified Debian Bookworm Tesseract packages. The included offline smoke script ran there as a non-root user. The image workflow in this repository builds the actual Docker image and runs that check on GitHub Actions when the repository is published.

## Performance measurements

The initial JavaScript asset fell from **100.92 kB to 93.23 kB gzip** with route splitting. CSS moved from **7.44 kB to 7.87 kB gzip**. Individual workspaces load on demand. The dashboard and history query only the summary fields they display. A regression check verified that a text-only scan issues zero verified-feed queries. Moderation and feed queries have supporting indexes.

One warm-up and eight measured requests per module used the supplied authenticated benchmark, small fixed inputs, real local PostgreSQL, a single process and no external lookups. RSS is the sampled API process plus children. PostgreSQL is separate. Results apply to this Linux verification host.

| Module | Median ms | Sample p95 ms | Peak tree RSS MiB |
| --- | ---: | ---: | ---: |
| URL | 20.8 | 139.7 | 113.6 |
| SMS / WhatsApp | 17.1 | 18.7 | 114.7 |
| Email | 19.8 | 22.6 | 114.7 |
| Job offer | 19.0 | 24.0 | 114.7 |
| UPI | 17.6 | 34.6 | 114.7 |
| Screenshot OCR | 200.5 | 281.3 | 141.7 |
| QR | 78.7 | 90.9 | 138.8 |

## Remaining verification limits

- Native Windows 11 installation, PowerShell 5.1, local antivirus behaviour and the owner’s actual database require the [Windows verification checklist](WINDOWS.md). The Phase 4 acceptance on the laptop predated this release.
- This environment had no Docker daemon or container socket. An actual OCI image build, its base-image OS vulnerability scan, an enforced 512 MiB container load test, and a live Render/Neon rollout remain unverified here. The staged runtime and TLS database rehearsals above exercised application behaviour independently.
- No fresh production PhishTank snapshot was bundled. Official advisories were checked, and the importer was exercised with isolated test records. A provider download attempt timed out. Live optional RDAP and Google Web Risk responses were not used to validate detection rates.
- Chromium automation and selected automated accessibility checks do not cover Safari, Firefox, every assistive technology or every viewport. OCR under poor lighting, handwriting and arbitrary multilingual messages remains fallible. The local benchmark does not establish capacity under sustained traffic on a free instance.

## Repeat the checks

From the extracted Windows project root, run `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\verify.ps1`. Use a configured `scamshield_test` database and English Tesseract. The suite creates and drops its own test schema. For the benchmark, run `..\.venv\Scripts\python.exe -m ml.benchmark --samples 8` from `backend`. See [upgrade/recovery](UPGRADE.md) and [deployment](DEPLOYMENT.md) for the database and hosted-service checks.
