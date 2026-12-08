# Publish ScamShield and deploy on Render with Neon

Use a dedicated Neon PostgreSQL database and one free Render Docker web service. Production accepts one restricted login. A laptop with PostgreSQL 18 client tools performs migrations and private backups. The running web process never needs a migration or database-owner password.

## 1. Publish the source to GitHub

Start in the extracted `ScamShield_Final` project root. These commands create a new private repository under the GitHub account you select with `gh auth login`. Install Git and GitHub CLI first. The initial commit also requires a Git author name and email. Check the gh account and the staged file list before publishing. Keep `.env`, private keys, scan exports, backup dumps and real submissions out of Git.

```powershell
Set-Location "$HOME\Downloads\ScamShield_Final"
gh auth login
gh auth status
git init -b main
git check-ignore -- .env
git add .
git diff --cached --name-only
git commit -m "Release ScamShield final application"
gh repo create ScamShield --private --source=. --remote=origin --push
```

For an existing repository, create a fresh clone in a different directory, extract the original release ZIP over that clone, review the diff, and push through a branch. This preserves unrelated repository history. Use your actual remote if its name differs.

```powershell
Set-Location "$HOME\Downloads"
git clone https://github.com/susheel169/ScamShield.git ScamShield_Publish
Set-Location .\ScamShield_Publish
git switch -c release/final
Expand-Archive -LiteralPath "$HOME\Downloads\ScamShield_Final.zip" -DestinationPath . -Force
git status --short
git add .
git diff --cached --name-only
git commit -m "Release ScamShield final application"
git push -u origin release/final
gh pr create --base main --head release/final --title "ScamShield final release" --body "Cumulative final release with backed-up migrations, reviewed reporting, and single-origin deployment."
```

When the change reaches `main`, the included GitHub Actions workflow builds the Dockerfile and executes the non-root, offline OCR/model smoke test with a 512 MiB container memory limit. Review the actual Actions result for your commit.

## 2. Prepare the Neon database

1. In Neon, create a project and branch for ScamShield. Select a region near your Render web service when available. Create a **database named `scamshield`** owned by the project’s administrative role. Use a supported PostgreSQL version, preferably 18.
2. From **Connect**, select that branch and database, then the **direct** connection. Copy the hostname by itself (no protocol, password, port, path or `-pooler` suffix). Record the owner role name. Keep the owner password on your laptop.
3. From the extracted project root, reuse its Python 3.12 environment or create one as below. The operator helper prompts privately, verifies the server certificate and hostname, writes and validates a custom-format backup, then applies migrations, checks schema consistency, and applies the restricted grants.

```powershell
Set-Location "$HOME\Downloads\ScamShield_Final"
if (-not (Test-Path .\.venv\Scripts\python.exe)) { py -3.12 -m venv .venv }
$pythonExe = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $pythonExe -m pip install -r .\backend\requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Python setup failed.' }
$neonHost = Read-Host 'Direct Neon hostname only'
$operatorRole = Read-Host 'Neon database owner role'
$pgTools = Join-Path $env:ProgramFiles 'PostgreSQL\18\bin'
$backupFolder = Join-Path $env:LOCALAPPDATA 'ScamShield\NeonBackups'
$opArgs = @('--host',$neonHost,'--owner',$operatorRole,'--pg-bin',$pgTools)
Push-Location .\backend
try {
    & $pythonExe -m app.release @opArgs migrate --backup-dir $backupFolder
    if ($LASTEXITCODE -ne 0) { throw 'Database preparation failed.' }
    & $pythonExe -m app.release @opArgs set-runtime-password
    if ($LASTEXITCODE -ne 0) { throw 'Password setup failed.' }
} finally { Pop-Location }
```

Choose and save a unique strong password when psql prompts for `scamshield_runtime`. Use that password in Render. The helper defaults to the pinned Python CA bundle. To use a vetted organisational CA, add `'--ca','C:\path\to\trusted-roots.pem'` to `$opArgs`. The helper supplies `verify-full` to SQLAlchemy, pg_dump and psql. Keep the actual DNS hostname for certificate verification.

`deploy/neon-runtime.sql` creates a SQL login with `NOINHERIT` and no role memberships, database ownership, schema creation, temporary-table or migration rights. It reads the catalogue and indicators, writes application records and appends audit/moderation events. SQL grants and a registration trigger protect role assignment. Provision administrators with the operator command below. Neon console-created roles may receive `neon_superuser` membership, so let the shipped SQL create the runtime role. Inspect the SQL before using an existing database. It revokes public write/create privileges within the dedicated ScamShield database. [Neon roles](https://neon.com/docs/manage/roles) · [Verified connections](https://neon.com/docs/connect/connect-securely)

## 3. Create the Render service

In Render, choose **New → Blueprint**, connect the GitHub repository and choose the branch containing this release. Review the single `web` service in `render.yaml`. Choose the Free instance. The dashboard may allocate a different public service hostname. Use the exact address Render assigns. Enter the two secret-input prompts for the database hostname and runtime password and apply the blueprint. Use the repository root as Docker context; the image defines the start command. Set the health check path to `/api/v1/health/ready` if configuring the service manually.

| Environment variable | Production setting |
| --- | --- |
| `SCAMSHIELD_ENV` | `production` |
| `SCAMSHIELD_DB_HOST` | Direct Neon hostname from step 2 |
| `SCAMSHIELD_DB_PORT` / `SCAMSHIELD_DB_NAME` | `5432` / `scamshield` |
| `SCAMSHIELD_DB_USER` | `scamshield_runtime` |
| `SCAMSHIELD_DB_PASSWORD` | Private runtime-role password |
| `SCAMSHIELD_DB_SSLMODE` | `verify-full` |
| `SCAMSHIELD_DB_CA` | `/etc/ssl/certs/ca-certificates.crt` |
| `SCAMSHIELD_SECRET` | Blueprint-generated random value. Preserve it across upgrades. For manual setup use a cryptographically random secret of at least 32 characters. |
| `PORT` | Supplied by Render. The entry point binds `0.0.0.0:$PORT` with one worker. Default for local Docker is 10000. |
| `RENDER_EXTERNAL_HOSTNAME` | Supplied by Render. Becomes an exact accepted Host and HTTPS Origin. |
| `SCAMSHIELD_PUBLIC_HOSTS` | Optional comma-separated exact additional public domains, also verified in Render. Required if running the image outside Render without its hostname variable. |
| `SCAMSHIELD_TRUSTED_PROXY_IPS` | Empty by default. Supply only independently established immediate ingress IPs/CIDRs if relying on forwarded client IPs. The startup check rejects a wildcard or a catch-all network. |
| `SCAMSHIELD_OCR_LANGUAGES` | `eng` by default. The image includes `eng`, `hin` and `tel`. Set `eng+hin+tel` if required and retest latency. |
| `OMP_THREAD_LIMIT` | `1` in the image |
| `SCAMSHIELD_RDAP_ENABLED` / `SCAMSHIELD_WEBRISK_KEY` | Off / unset for the standard free deployment |

All browser URLs on the service use the same HTTPS origin. The app uses the configured HTTPS scheme behind TLS termination, validates Host and Origin, and disregards untrusted forwarding headers. With default proxy settings, users arriving through the same ingress address can share the peer rate budget. Account-specific budgets still apply. A trusted network is an operational fact to confirm with the host. [Render networking and ports](https://render.com/docs/web-services) · [Render environment](https://render.com/docs/environment-variables) · [Health checks](https://render.com/docs/health-checks)

## 4. Verify and operate

```powershell
$site = (Read-Host 'Your exact https:// Render origin').TrimEnd('/')
Invoke-RestMethod "$site/api/v1/health/live"
Invoke-RestMethod "$site/api/v1/health/ready"
Start-Process "$site/dashboard"
```

The health results should be `live` and `ready`. Check the actual deployed Git commit and the native smoke job. Use a new test account to sign in, inspect an inert `https://example.org/help` URL, upload a benign QR or screenshot, save a theme and reopen a retained report. In browser storage, check for the `__Host-scamshield_session` cookie with Secure, HttpOnly and SameSite=Lax. A member opening `/admin` should reach the access-restricted screen.

Create an administrator privately. These commands reuse `$pythonExe` and `$opArgs` from step 2. The operator password and the new administrator password are prompted separately.

```powershell
Push-Location .\backend
try {
    $adminEmail = Read-Host 'New administrator email'
    $adminName = Read-Host 'Administrator display name'
    & $pythonExe -m app.release @opArgs create-admin --email $adminEmail --name $adminName
} finally { Pop-Location }
```

- To deploy an update, back up and run `app.release @opArgs migrate --backup-dir $backupFolder` from the backend before switching the deployed application to the new schema. For a future incompatible change, pause writes during the change window. The migrations and grants may be reapplied. Changing the runtime password is a separate operation.
- For physical cleanup of expired rows across inactive accounts, run `& $pythonExe -m app.release @opArgs purge-expired` from the backend periodically. Expired scans are immediately hidden by the API age predicate; scans and retention changes also clean the member’s records.
- To install a trusted PhishTank snapshot, use `& $pythonExe -m app.release @opArgs import-feed 'C:\private\online-valid.csv' --as-of 'YYYY-MM-DDTHH:MM:SS+00:00'` with the snapshot’s true acquisition/publication time. Keep the CSV outside Git. The local [security guide](SECURITY.md) explains provenance and freshness.
- For a 503 on readiness, check that the app points to the migrated database, connection host/CA are correct, and restricted grants were applied. An unknown Host returns 400. An unrecognised browser Origin returns 403. Locally recorded data and cookies are separate from a newly created hosted account/database.
- For recovery, inspect an isolated restore or a Neon branch first. Retain prior code and backup until you verify the deployed path. A rollback of a Render image alone does not reverse a database migration.

## Free-tier operating limits

Render Free can sleep after 15 minutes without inbound traffic. Waking the web service and the database can delay the first request. Free web files are ephemeral. Keep backups outside the service. Free instance hours, build time, bandwidth, Neon storage, compute and connection limits apply to your account. Health probes and active connections can consume database compute. The container limits expensive parallel work and keeps only a small connection pool. Image throughput and OCR latency depend on input size and available CPU. This configuration is intended for a project demonstration or small workloads. It carries no uptime or maximum-load guarantee. [Render Free](https://render.com/docs/free) · [Neon plans and quotas](https://neon.com/pricing)
