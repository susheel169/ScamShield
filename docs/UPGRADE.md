# Upgrade and recovery on Windows 11

Use the folder that currently works on your laptop. It must contain the original root `.env`, `backend`, `frontend` and `scripts`. Keep it and its configuration private.

1. Stop both old development servers with Ctrl+C. Keep PostgreSQL 18 running. Closing active writers makes the backup an unambiguous recovery point.
2. Extract the final archive into a new directory. Run the upgrade from that directory.

```powershell
Set-Location "$HOME\Downloads"
Expand-Archive -LiteralPath .\ScamShield_Final.zip -DestinationPath .\ScamShield_Final
Set-Location .\ScamShield_Final
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\upgrade.ps1 -PreviousRoot "$HOME\Downloads\ScamShield_Phase_4"
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

If already extracted, start at the second `Set-Location`. A custom backed-up storage location can be passed as `-BackupDirectory 'D:\PrivateBackups\ScamShield'`. Backup files contain private account and report data. Keep them on an access-controlled disk with adequate free space.

## What the upgrader verifies

The script creates the new Python environment, copies the previous private configuration only if needed, compares database/session identity, and locates PostgreSQL 18 client tools. It checks the database name and known schema revision. It writes a timestamped custom-format dump to a temporary file, validates the archive with `pg_restore --list`, and renames it before the migration may proceed. A backup or build failure stops the upgrade.

Alembic migrates under a database transaction and an advisory lock. The new revision `20261206_0003` follows `20261205_0002`. It adds optional report metadata, a moderation permission, indexing, and versioned decisions. The published aggregate starts from actual moderated rows. The existing session secret, saved preferences, model files and historical reports carry forward. The new runtime can read older report shapes.

## Verify after restarting

- Open the previous localhost origin in the same browser. A still-valid account session should open the dashboard. A naturally expired session requires sign-in.
- Verify your profile, theme, retention preference, saved scan count and one existing report. Open an existing administrator account and confirm the new moderation queue is available.
- Confirm database readiness and run the verification checklist in [WINDOWS.md](WINDOWS.md).

```powershell
Invoke-RestMethod http://localhost:8000/api/v1/health/ready
Get-ChildItem "$env:LOCALAPPDATA\ScamShield\Backups" -Filter *.dump |
    Sort-Object LastWriteTime -Descending | Select-Object -First 3 Name,Length,LastWriteTime
```

## Recovery

If an upgrade stops, preserve its backup and read the first error. Correct a stopped service, insufficient disk space, missing client tools or a mistaken previous-folder path before retrying the same upgrade command. Avoid downgrading a populated moderation database.

To rehearse recovery, restore into a newly created, separate recovery database. Use an unused name. The sequence stops if creation fails. The passwords are entered at the PostgreSQL prompts. The commands do not point the application at the recovery database.

```powershell
$pgTools = Join-Path $env:ProgramFiles 'PostgreSQL\18\bin'
$archive = Read-Host 'Full path to the backup .dump'
$recoveryDb = 'scamshield_rehearsal_' + (Get-Date -Format 'yyyyMMdd_HHmmss')
& "$pgTools\pg_restore.exe" --list $archive | Select-Object -First 12
& "$pgTools\createdb.exe" -h localhost -p 5432 -U postgres -O scamshield_app $recoveryDb
if ($LASTEXITCODE -ne 0) { throw 'Recovery database creation failed.' }
& "$pgTools\pg_restore.exe" --exit-on-error --single-transaction --no-owner -h localhost -p 5432 -U scamshield_app -d $recoveryDb $archive
if ($LASTEXITCODE -ne 0) { throw 'Recovery restore failed.' }
& "$pgTools\psql.exe" -X -h localhost -p 5432 -U scamshield_app -d $recoveryDb -c 'SELECT version_num FROM alembic_version; SELECT count(*) FROM users;'
```

Use the restored database for inspection. Replacing a live database requires a separate operator decision because it would discard changes made after the backup.
