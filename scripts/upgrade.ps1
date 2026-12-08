[CmdletBinding()]
param(
    [string]$PreviousRoot,
    [string]$BackupDirectory = (Join-Path $env:LOCALAPPDATA 'ScamShield\Backups')
)
$ErrorActionPreference = 'Stop'
if (-not $PreviousRoot) { $PreviousRoot = Read-Host 'Full path to the working previous ScamShield folder containing .env' }
$oldRoot = (Resolve-Path -LiteralPath $PreviousRoot).Path
$projectRoot = (Resolve-Path (Split-Path -Parent $PSScriptRoot)).Path
if ($oldRoot -eq $projectRoot) { throw 'Extract the cumulative ZIP to a new folder first.' }
$oldEnv = Join-Path $oldRoot '.env'
if (-not (Test-Path -LiteralPath $oldEnv -PathType Leaf)) { throw 'The selected previous ScamShield folder must contain its existing .env.' }
$pgTools = Join-Path $env:ProgramFiles 'PostgreSQL\18\bin'
if (-not (Test-Path (Join-Path $pgTools 'pg_dump.exe'))) {
    $pgTools = Split-Path (Get-Command pg_dump.exe -ErrorAction Stop).Source
}
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
Push-Location $projectRoot
try {
    & node.exe -e "if (process.versions.node.split('.')[0] !== '24') process.exit(1)"
    if ($LASTEXITCODE -ne 0) { throw 'Install Node.js 24 before upgrading.' }
    if (-not (Test-Path $python)) {
        & py.exe -3.12 -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Python environment creation failed.' }
    }
    & $python -m pip install -r backend\requirements-dev.txt
    if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed.' }
    if (-not (Test-Path -LiteralPath '.env')) { [System.IO.File]::Copy($oldEnv,(Join-Path $projectRoot '.env'),$false) }
    Set-Location (Join-Path $projectRoot 'backend')
    & $python -m app.backup --previous-root $oldRoot --directory $BackupDirectory --tools-dir $pgTools
    if ($LASTEXITCODE -ne 0) { throw 'A verified backup is required before migrating.' }
    Set-Location (Join-Path $projectRoot 'frontend')
    & npm.cmd ci
    if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
    & npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
    Set-Location (Join-Path $projectRoot 'backend')
    & $python -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Migration failed. Keep the backup and inspect the database connection.' }
    & $python -m alembic check
    if ($LASTEXITCODE -ne 0) { throw 'Database schema verification failed.' }
    Write-Host 'Upgrade complete. Run scripts\start.ps1 in the new folder.'
} finally { Pop-Location }
