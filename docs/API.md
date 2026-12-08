# API reference

Paths below are relative to `/api/v1`. The running application serves the complete operation and payload schema at `/api/v1/openapi.json` and an HTML index at `/api/v1/docs`. JSON inputs reject unknown properties. Never put raw submissions in a query string.

## Browser contract

Fetch `GET /auth/csrf` with the same cookie jar before a write. Send the returned `token` as `X-CSRF-Token` and use an allowed exact `Origin`. This includes registration, login and logout. All other workspace operations require an active session. A missing session yields 401, forbidden origin/token or missing permission 403, a missing scoped resource 404, an invalid state or stale revision 409, a body limit 413, unsupported media 415, invalid fields 422 and throttling 429. The backend can return 408 for a body deadline. The readiness endpoint returns 503 for a database, grant or schema problem.

| Method and route | Inputs and result |
| --- | --- |
| GET /auth/csrf | Returns a token and issues a pre-authentication cookie when needed. |
| POST /auth/register | `display_name`, `email`, `password`. Creates a standard account, starts a session and returns the account (201). |
| POST /auth/login | Email and password. Returns the account and rotates the browser session. |
| GET /auth/me | Account identity, role, profile and preferences. |
| POST /auth/logout | Revokes the current session and clears its cookies (204). |
| POST /auth/password | `current_password` and `new_password`. Revokes all sessions on success (204). |
| PATCH /profile | `display_name`. Returns the updated account. |
| PUT /preferences | `theme` (`light`, `dark`, `system`) and `retention_days` (0, 7, 30, 90). Shortening retention removes out-of-window records. |
| GET /capabilities | Public catalogue of seven modules and input kinds. |
| GET /dashboard | Completed count, low/medium/high distribution, latest five visible records. |
| POST /scans | `module`, `content`, UUID `request_key`. Optional `lookup` for a direct URL. URL, message, email, job and UPI accept JSON. Returns the report. |
| POST /scans/{module}/file | Raw body and `X-Submission-ID` UUID. Screenshot/QR accept PNG or JPEG up to 5 MiB and 8 MP. Email accepts `message/rfc822` up to 256 KiB. |
| GET /scans/{id} | Owner-visible record, finding count and saved analysis if present. Transient extracts and preview are unavailable on replay. |
| GET /history | Optional `module`, `risk`, `status`, `order=newest\|oldest`, exact UUID `record_id`, `offset`, `limit` (1–50). Returns `items` and `total`. |
| DELETE /history/{id} | Erases the owned scan and its findings and evidence (204). Linked community evidence becomes unavailable. |
| GET /intelligence/status | Installed source, verified digest count, current digest count, last snapshot time, freshness, and optional provider flags. |
| GET /health/live | Process liveness, independent of the database. |
| GET /health/ready | Schema head and database availability. Production additionally checks the runtime privilege boundary. |

## Community and administrator operations

| Method and route | Inputs and result |
| --- | --- |
| POST /community/reports | `channel` (one of the seven module IDs), `category` from `shared/report-patterns.json`, UUID `request_key` and optional `scan_id`. A linked scan must be owned, retained, completed and in the same channel. Returns report ID, classification, status, revision and timestamps (201). |
| GET /community/reports | Own reports. Optional `state`, `category`, `order`, offset 0–100,000 and limit 1–50. |
| POST /community/reports/{id}/withdraw | Current `revision`. Closes the report, removes any published count and detaches the scan. |
| GET /community/summary | Signed-in aggregate of published category/channel pairs and total reviewed reports. |
| GET /admin/overview | Account totals and database readiness. |
| GET /admin/users | `q` searches name/email (up to 80 characters), `status=all\|active\|disabled`, `order=newest\|oldest`, `offset`, `limit`. |
| PATCH /admin/users/{id}/status | Boolean `active`. Disabling a member revokes that account’s sessions. Administrator accounts are managed offline. |
| GET /admin/audit | Paginated security-sensitive actions, timestamps and scoped account IDs. |
| GET /admin/community | Moderator queue. Shares the member list filters. Oldest first by default. |
| GET /admin/community/{id} | Report metadata, currently available redacted finding codes, own-report flag and latest 30 decision events. |
| POST /admin/community/{id}/decision | `revision`, `action`, and the applicable `reason`. Returns the updated report. |

| Current state | Action | Reason | Result |
| --- | --- | --- | --- |
| submitted | review | Omit or null | in_review |
| in_review | publish | pattern_consistent | closed, published |
| in_review | dismiss | insufficient_evidence, duplicate or outside_scope | closed, dismissed |
| closed, except withdrawn | reopen | needs_review | in_review |

Only another authorised moderator may act on a submission. Legacy rows without a recognised classification cannot be published. Withdrawal is available to the owner, including after publication. A stale version must be refreshed before another decision. Publication never writes to the verified URL indicator tables.

## Report semantics

A report includes module, quality, verdict, summary, next step, version, findings, checks and limitations. Each finding identifies a detector/version, source kind, evidence and rationale. A saved report has a UUID. With history off the ID is null. Replaying a retained completed scan with the same account, module and key returns its stored report. Text entries accept at most 12,000 characters and direct URLs at most 4,096. File bytes use the file endpoint. Plaintext, uploaded images and raw email are excluded from persisted report detail.
