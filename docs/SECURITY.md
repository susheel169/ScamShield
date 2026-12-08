# Security, privacy and external intelligence

## Submission and storage

The browser holds drafts in memory until submission or navigation. The API processes submitted text and files in memory. The history database stores authored descriptions of patterns, check statuses, versioned sources, timestamps and risk. Raw URLs, messages, sender addresses, UPI IDs, uploads, OCR text, decoded payloads and thumbnails are excluded from scan storage. A user can review a processed image and extracted details in the immediate response. Switching pages discards those transient details. API and HTML responses set Cache-Control to no-store. Successful hashed static assets use immutable caching.

| Boundary | Implementation and remaining exposure |
| --- | --- |
| Accounts and ownership | Existing Argon2id hashes, HTTP-only session cookies, exact Origin and session-bound CSRF. Per-account read, delete and finalization queries. Admin privileges govern account status and audits. A guessed foreign scan ID receives the same 404 as a missing ID. |
| Data integrity | Bound SQLAlchemy parameters, owner/request UUID uniqueness, transactionally stored reports and cascading evidence deletion. Access and current retention are checked again at finalization. A request interrupted before completion can leave a pending row for up to five minutes before the next access. |
| Browser output | React text nodes display extracts. No submitted destination becomes a hyperlink. Built CSP restricts assets to self, allows data only for images, denies frames, scripts from other origins, object embeds, payment APIs and referrers. Development Vite also allows its own hot reload. |
| Files | JSON defaults to 64 KiB. PNG and JPEG have a 5 MiB limit, 8 million pixels, maximum side of 8,192 and one frame. Claimed format must match Pillow's decoder. Metadata is discarded and only a new JPEG thumbnail can reach the browser. A subprocess isolates native decoding with a 9-second timeout. Linux also caps its address space at 512 MiB. Windows uses the byte, dimension, concurrency and timeout bounds. |
| Email | UTF-8 paste or text-format RFC 5322 file up to 256 KiB. MIME complexity is bounded, with up to 30 processed parts and 8 levels. Binary or headerless file uploads are rejected. Attachment text, tracking images, styles and scripts are excluded from execution. The provenance of pasted Authentication-Results is unknown. |
| Compute and abuse | Local development allows three concurrent scans and two file bodies. Production allows two scans and one file body. Both permit one native image scan per process, 15 seconds for body arrival, one Tesseract thread and a 10-second recognition deadline. Each 10-minute window permits 40 scans/account and 140/peer. External requests have an additional 8/account and 30/peer budget. Quota exhaustion or busy workers return 429. |
| Model files | Only bounded JSON coefficient arrays of the expected shape and SHA-256 checksum are loaded. Code, pickle and third-party model uploads have no inference path. A missing or altered artifact makes that check unavailable. Model files and their reference pins both require a trusted release source. |
| Logs and backups | Request logs include route templates, method, timing, status and an opaque ID. SQL bindings are hidden. Rate counters use purpose-scoped HMACs. Audit contains fixed action names and account UUIDs. Account and credential tables still contain sensitive data. Restrict access to PostgreSQL, private configuration, backups and the operator machine. |

History defaults to 30 days with Off, 7 and 90 also available. Reads immediately exclude expired rows. Changing the window purges out-of-scope records and their children. Submitting a scan also runs owner-scoped cleanup. For unattended or idle accounts, `python -m app.cli purge-expired` removes stale data as an operator action. A database backup has its own retention and access controls. OS swap, browser extensions, filesystem snapshots and unaffiliated reverse proxies lie outside the application's data lifecycle.

## Network policy

By default the server makes **zero external lookup requests**. URL parsing uses the public suffix snapshot bundled in tldextract with online refresh disabled. The application never resolves or visits the submitted host, follows its redirects or retrieves its page, regardless of consent. Eligibility uses a parsed public, named HTTP(S) destination with no embedded credentials. External lookups are supported only for direct URL submissions with the checkbox selected.

| Optional source | Input leaving the server and access conditions | Quota, failure and provenance |
| --- | --- | --- |
| Verisign RDAP | Only the registered domain for supported `.com` and `.net` is sent to `rdap.verisign.com`. Enable `SCAMSHIELD_RDAP_ENABLED=true`. The registry date is shown when returned for the expected domain. | Registry access is subject to operator policies and throttling. No universal numeric quota is assumed. 429, failure, missing data and unsupported suffixes get explicit coverage statuses. [IANA bootstrap](https://data.iana.org/rdap/dns.json) |
| Google Cloud Web Risk Lookup | With a project authorised to use Web Risk, configure the private `SCAMSHIELD_WEBRISK_KEY`. The fixed Google endpoint receives the eligible URL including its path, without a fragment. Queries and embedded credentials are withheld. Restrict the key to Web Risk and set a project quota/budget. | Google lists 6,000 SearchUris requests per minute shared across a project as of 6 December 2026. Project limits, Cloud service terms and billing apply. The application asks for SOCIAL_ENGINEERING and MALWARE. A provider response is labelled external reputation. [Lookup](https://cloud.google.com/web-risk/docs/lookup-api) · [Quotas](https://cloud.google.com/web-risk/quotas) · [Pricing](https://cloud.google.com/web-risk/pricing) |
| PhishTank verified online snapshot | An operator obtains the official uncompressed online-valid CSV independently and imports it locally. Only canonical URL digests from rows marked verified and online are retained. No URL is sent on a scan. | Official databases refresh hourly. Automated downloads require following the provider's application-key and User-Agent guidance. Its terms address commercial use of the defined Data and give no accuracy warranty. The ZIP contains no feed. [Developer information](https://phishtank.org/developer_info.php) · [Terms](https://phishtank.org/terms.php) |

Each live integration runs in a one-shot subprocess with a minimal environment and a 5-second deadline. Only fixed HTTPS authorities are supported. All resolved IPs must be public and non-multicast. The socket connects to the checked IP with certificate hostname verification, rejects redirects and accepts at most 64 KiB of response data. A submitted URL cannot select the network destination. Private paths or tokens may still exist in an eligible URL path, so external lookup requires per-submission consent.

To enable a feed, work from `backend` and use a trusted snapshot acquired in the previous 24 hours. Provide the snapshot's actual published/acquisition time with timezone. Re-importing replaces only that source's previous rows in one transaction. Expired snapshots cannot yield a verified verdict.

```powershell
$csv = Read-Host 'Full path to the trusted online-valid CSV'
$asOf = Read-Host 'Actual snapshot timestamp including timezone, in ISO 8601'
..\.venv\Scripts\python.exe -m app.detection.feed $csv --as-of $asOf
```


## Identity, browser and database review

| Surface | Implemented controls and verification |
| --- | --- |
| Accounts and sessions | Argon2id, 64 MiB, three iterations, one lane. Opaque random session tokens, stored as digests. Login rotates sessions, expiry and revocation are enforced on access, password changes revoke all sessions, and disabling a member revokes active sessions. Local CLI provisions administrators. |
| Browser writes | Exact scheme, host and port in the Origin allowlist and a session-bound CSRF token. Anonymous login/registration use a short-lived signed gate token. HTTPS production cookies are host-only, path /, Secure, HttpOnly and SameSite=Lax. |
| XSS and browser isolation | React renders submitted values as text. Saved HTML, scripts, QR actions and email attachments are never executed. Production CSP allows local scripts/styles/fonts and image previews, disallows framing and objects, and enables HSTS, nosniff and no-referrer. |
| Database and authorization | Parameterised SQLAlchemy queries, escaped literal account search, fixed sort choices, owner- and retention-scoped history, permission-checked moderation, locked state transitions and explicit revisions. Missing/mismatched scan links return 404. |
| Network and ingress | Exact accepted public domains, canonical HTTPS origin, one Uvicorn worker. Untrusted forwarding headers are ignored. Explicitly configured trusted peer ranges require operator verification. Optional external integrations retain the existing fixed-provider, verified-TLS and address-validation controls above. |
| Resource exhaustion | The request body must arrive within 15 seconds. Limits cover JSON bytes, direct text, raw images, EML, dimensions, frames and native worker timeouts. In production there is one upload reader, one image processor, up to two concurrent scans, one password hash, and a database pool of two plus two overflow connections. |
| Community privacy | Fixed category and channel; optional consent to share retained finding codes. No free-text allegations, files, email addresses, raw submissions or account identities in public aggregates. A different administrator decides publication. Withdrawal detaches evidence and removes the contribution. |
| Secrets and telemetry | Root private configuration and backups are excluded from Git and image context. Request logs contain route template, method, status, duration and request ID. Neither proxy trust nor verified URL status comes from client-submitted claims. |
| Database role | Local development uses its dedicated database owner for migrations. Production separates the operator from a restricted SQL runtime role. Runtime cannot run DDL, change role assignments, create SQL roles, write to verified indicators or delete the audit trail. Production readiness checks the selected privilege boundary. |

## Boundaries the operator owns

Use HTTPS outside loopback and protect the database, backups and operator terminal. A process holding the runtime login can access the application rows permitted by that role. Database administrators and the hosting providers remain privileged. Access-control checks at the API do not provide encryption from the database owner. Running native image libraries on untrusted content also makes regular OS and library updates important. Avoid logging query strings or request bodies in any separately configured reverse proxy.

The free service uses request-driven checks. Expired scans are excluded immediately and physically removed on owner cleanup or an operator-wide purge. Withdrawn structured reports and their decision history are kept for review accountability. Backups have their own retention. A full dependency and container OS advisory check should accompany each rebuild. The executed application advisory scans and environment limits are documented in [VERIFICATION.md](VERIFICATION.md). See [deployment](DEPLOYMENT.md) for operator commands and trusted ingress settings.
