# ScamShield

ScamShield helps people inspect a suspicious link, message, job offer, payment request, screenshot or QR code before acting on it. Each assessment shows the evidence, checks performed, limitations and a practical next step. It runs locally on Windows or as one same-origin web service backed by PostgreSQL.

## Problem and objectives

A convincing sender name, an urgent deadline or an authentic-looking payment screen can hide a risky request. A single opaque score gives a user little help deciding what to verify. ScamShield identifies specific patterns, explains their relevance, and distinguishes an exact verified indicator from a statistical signal or an unconfirmed community report. It aims to minimise how much of the original submission an operator needs to retain.

## Features

| Workspace | What it does |
| --- | --- |
| Scan center | Seven working scanners for URLs, SMS/WhatsApp, email text or EML, job offers, UPI requests, screenshots and QR images. Pasted content and decoded destinations are never opened or executed. |
| Scan report | Evidence grouped by source and severity, processing quality and recommended action. Screenshots, extracted excerpts and payment details are transient. |
| Personal dashboard and history | Actual retained activity, recent reports and risk distribution. Filter by channel, risk or processing status, sort, search an exact scan ID and erase an owned record. Retention can be off or 7, 30 or 90 days. |
| Community reports | Submit a structured pattern, optionally share finding codes from a retained owned scan, follow its review or withdraw it. Only published reviews contribute to aggregate counts. |
| Moderation | An administrator can review, publish, dismiss or reopen a report. Each decision has a history. Concurrent edits are detected, and a moderator cannot approve their own submission. |
| Threat intelligence | Timestamped, operator-imported PhishTank coverage, provider availability and links to official CERT-In and NPCI advisories. A new installation starts with no indicator feed or community activity. |
| Administration and accessibility | Account search and status controls, session revocation, audit records, keyboard navigation, mobile navigation, and persistent light, dark and system themes. |

## Architecture and technology

The React and TypeScript client uses Vite, React Router, Lucide, locally hosted fonts and a lightweight SVG chart. FastAPI serves the compiled client and JSON API. SQLAlchemy, psycopg and Alembic manage PostgreSQL. Argon2id protects passwords. OCR uses Tesseract and Pillow, and QR decoding uses ZXing-C++. The runtime loads pinned model weights from JSON. NumPy and scikit-learn are used only for training.

```mermaid
flowchart TD
    B["Browser"] --> A["FastAPI and built React client"]
    A --> E["Offline rules and local models"]
    E --> W["Bounded OCR and QR subprocesses"]
    A --> P["PostgreSQL"]
    E --> I["Local verified URL digests"]
```

The operator runs backups, migrations, feed import and administrator provisioning separately. Optional external lookups require both configuration and explicit consent on a direct URL submission. See [architecture](docs/ARCHITECTURE.md) and [API reference](docs/API.md).

## Detection and evaluation

A critical signal or strong evidence from independent signal families can raise a high-risk verdict. A fresh exact verified URL digest has its own verdict. A spam-model signal, an ordinary UPI address, HTTPS or a personal recruiter email cannot establish fraud by itself. Insufficient evidence is displayed separately and excluded from completed-risk totals. A low-risk result cannot guarantee safety.

| Shipped model | Held-out examples | Positive-class precision | Recall | F1 | Accuracy |
| --- | ---: | ---: | ---: | ---: | ---: |
| Phishing URL · logistic regression | 35,274 | 99.34% | 96.18% | 97.74% | 98.11% |
| English SMS spam · linear SVM | 777 | 97.62% | 89.13% | 93.18% | 98.46% |

The two tasks use different UCI datasets. The SMS classifier measures spam, which can include ordinary marketing. There is no measured overall accuracy for the seven-scanner product. See [data provenance, split design, confusion matrices and reproducibility](docs/MODELS.md).

## Upgrade a working Phase 4 laptop

Stop the old ScamShield servers with Ctrl+C. Leave the PostgreSQL service running. These commands assume the ZIP and the working `ScamShield_Phase_4` folder are in Downloads. If the previous installation is elsewhere, change only `-PreviousRoot`.

```powershell
Set-Location "$HOME\Downloads"
Expand-Archive -LiteralPath .\ScamShield_Final.zip -DestinationPath .\ScamShield_Final
Set-Location .\ScamShield_Final
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\upgrade.ps1 -PreviousRoot "$HOME\Downloads\ScamShield_Phase_4"
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

Open `http://localhost:5173` using the same hostname and browser profile as before. The upgrader privately reuses the previous configuration, verifies a custom-format backup, builds the client, applies the migration and checks the schema. The default backup folder is `%LOCALAPPDATA%\ScamShield\Backups`. See [upgrade checks and recovery](docs/UPGRADE.md).

For a clean Windows installation, install Python 3.12, Node.js 24, PostgreSQL 18 with its client tools, and Tesseract with English language data. Extract the ZIP, then run the following from the project root.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

The [Windows guide and verification checklist](docs/WINDOWS.md) covers PostgreSQL PATH, native OCR, administrator setup, tests and troubleshooting.

## Security and privacy

The API uses opaque server-side sessions, session-bound CSRF tokens and exact Origin and Host validation. Production cookies use the `__Host-` prefix, HTTPS, HttpOnly and SameSite=Lax. Submissions are size limited, and uploaded content is processed by bounded subprocesses. The database retains authored findings and metadata for eligible scans. Logs omit request bodies, raw query strings, tokens and submitted destinations. Data already present in private database backups follows the operator’s backup retention policy. See the [security review and limitations](docs/SECURITY.md).

## Publish, deploy and verify

Follow the [GitHub, Neon and Render instructions](docs/DEPLOYMENT.md) for exact PowerShell commands, database grants and environment variables. A single non-root Docker process serves frontend and API. Only the restricted SQL login reaches Render. The operator performs backed-up migrations before deployment. No paid API is required.

Run the local verification suite from the Windows project root. English Tesseract and the separately provisioned `scamshield_test` database are required.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\verify.ps1
```

The [verification report](docs/VERIFICATION.md) records executed checks, model reproduction, upgrade results, performance measurements and remaining environment limitations.

## Known limitations

Rules offer partial English, Hindi and Telugu phrase coverage. The SMS model was evaluated on English. Image quality, unsupported scripts and novel fraud patterns can cause missed warnings. OCR cannot establish screenshot authenticity, QR decoding cannot identify the issuer, and UPI analysis cannot verify a payee or settlement. Fresh threat coverage requires a recent operator-supplied snapshot. Community counts reflect local reviewed submissions. Free hosting can sleep and is subject to memory, compute and database quotas.

## Developer

Susheel Kumar · B.Tech Computer Science and Engineering. [GitHub](https://github.com/susheel169)
