# Detection architecture

The React/TypeScript client submits explicit scans to FastAPI. PostgreSQL holds accounts, sessions, preferences, owned scan summaries, normalized findings and evidence. A single application process handles local development. No training or persistent image worker starts with the server.

## Detection path

1. The browser validates the input format in component memory. Submitting sends either JSON or a bounded binary body with a session and CSRF token.
2. The API checks the account, quotas and concurrency. With history enabled it commits a pending row before doing the expensive work. It reads the owner from the current session.
3. `app/detection/pipeline.py` routes content. URLs use a bundled public suffix list including private suffixes. Email exposes bounded text and anchor destinations without rendering HTML. Image workers decode pixels, discard metadata and produce the on-demand report thumbnail. QR parsing and text recognition lead into the same offline content checks. Embedded links never trigger external lookups.
4. Each detector returns stable finding codes, evidence families, category, severity, source type and name, version, explanation, limitation and recommended action. OCR can also supply engine confidence. Check statuses identify completed, limited, unavailable and disabled coverage. The pipeline removes duplicate codes within a submission. Distinct subchecks of the same name preserve mixed or incomplete results.
5. The service rechecks the live session and retention setting. One database transaction finalizes the scan, ordered findings and corresponding evidence. A user who disables history or deletes a pending scan during analysis receives no new stored copy. Extracted excerpts, masked payees and re-encoded preview images are transient.

## How verdicts are formed

The table is evaluated from top to bottom. There is no percentage risk score.

| Condition | Verdict | Dashboard band |
| --- | --- | --- |
| Exact URL hash in a fresh, operator-supplied verified PhishTank snapshot | Verified malicious indicator detected | High |
| One critical finding, or strong findings from at least two independent families | High-risk indicators detected | High |
| Any strong or caution finding | Suspicious indicators detected | Medium |
| Enough material was examined, with informational or no findings | No significant warning signs detected | Low |
| Too little readable or interpretable evidence | Insufficient information | Excluded |

For example, a link containing both a tracked brand and embedded user information has two signals from one address family. An explicit request to disclose an OTP is critical by itself. A listed Google Web Risk response is critical and identifies the provider. Only the exact local verified-indicator path sets the verified verdict. A model prediction, personal email address, HTTPS, registry age, payment screenshot, or payment identifier alone cannot establish fraud or legitimacy.

Completeness is recorded separately. An eligible check that times out yields a partial report when other checks can assess the material. An unreadable image can yield an unavailable result. Optional providers switched off by configuration or consent are marked off. A low result with limited coverage still requires verification before acting.

## Persistence and API

Revision `20261205_0002` follows the unchanged `20261204_0001`. The migration adds nullable report fields to existing tables, an owner/request-key uniqueness constraint and seven versioned pipeline catalogue entries. Historical rows retain their original fields, detector references, findings and timestamps. Their detail view shows the existing risk/status and finding count. Standard roles, sessions, preferences and legacy records are preserved.

| Endpoint under `/api/v1` | Meaning |
| --- | --- |
| `POST /scans` | JSON with `module`, `content`, a client-generated UUID `request_key`, and optional `lookup` for a direct URL |
| `POST /scans/{module}/file` | Authenticated binary upload for screenshot, QR or email. Supply the matching Content-Type and `X-Submission-ID` UUID |
| `GET /scans/{id}` | Owner-scoped record and saved report, subject to retention |
| `GET /history?module=job&offset=0&limit=20` | Retained records filtered by module with pagination |
| `DELETE /history/{id}` | Deletes the owned record and cascades through findings and evidence |
| `GET /dashboard` | Counts and bands from real retained, completed scans and the latest five records |
| `GET /intelligence/status` | Operator snapshot count, freshness and provider configuration flags |
| `GET /capabilities` | Seven implemented modules and their accepted input kinds |

Write requests use the original exact Origin and `X-CSRF-Token` mechanism. For stored submissions, a retry with the same account, module and request UUID returns the saved report once complete, without its transient extracts. An in-flight duplicate returns 409. Off keeps no deduplication record. A pending job interrupted for five minutes is marked failed on the owner's next list, report or submission request. No background task reruns old content.

The original authentication, profile, settings, administration, health and API-reference routes remain available. `shared/capabilities.json` connects the module selector and catalogue. Final revision `20261206_0003` adds structured community intake, record revisions, optional scan links, decision history and the `community.moderate` permission. Operator-imported, source-verified indicator records have a separate trust boundary.

## Report review and evidence access

An authenticated submission records a module, an approved pattern code and a per-owner idempotency key. The user can opt to link an owned, finished scan. Moderators see the finding codes only while its owner’s retention policy permits access. A row lock and revision protect each transition. The decision, reason, state and audit entry commit together. Published counts are grouped in SQL from current published rows. Reopening or withdrawal removes the count immediately. Community actions cannot produce a verified URL match.

History and dashboard list queries project summary fields and use the owner/time index. Moderation uses an index on state, creation time and UUID. A per-scan cache loads verified-feed availability on the first URL check. Text without an embedded URL performs zero feed queries. The frontend loads workspace routes on demand and fetches the active administration or community view. Content-hashed successful static assets have immutable caching. HTML and private responses use no-store.

New analyses carry pipeline version 4.0.0. The migration leaves earlier 2.3.0 detector catalogue rows intact. Historical reports retain their recorded versions and evidence. Both trained model artifacts keep their original hashes.
