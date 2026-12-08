# Run from the extracted repository with Windows PowerShell 5.1 or PowerShell 7.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
Push-Location $projectRoot
try {
    $null = Get-Command py.exe -ErrorAction Stop
    $null = Get-Command npm.cmd -ErrorAction Stop
    $pgClient = Get-Command psql.exe -ErrorAction SilentlyContinue
    if ($pgClient) {
        $psqlPath = $pgClient.Source
    } else {
        $psqlPath = Join-Path $env:ProgramFiles 'PostgreSQL\18\bin\psql.exe'
    }
    if (-not (Test-Path $psqlPath)) { throw 'Install PostgreSQL 18 with command-line tools, or add its bin directory to PATH.' }
    & node.exe -e "if (process.versions.node.split('.')[0] !== '24') process.exit(1)"
    if ($LASTEXITCODE -ne 0) { throw 'Use Node.js 24 for this project.' }
    if (-not (Test-Path $venvPython)) {
        & py.exe -3.12 -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 virtual environment creation failed.' }
    }
    & $venvPython -m pip install -r backend\requirements-dev.txt
    if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed.' }
    & $psqlPath -X -h localhost -p 5432 -U postgres -d postgres -f scripts\create-databases.sql
    if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL setup failed. See the message above.' }
    Set-Location (Join-Path $projectRoot 'backend')
    if (-not (Test-Path (Join-Path $projectRoot '.env'))) {
        & $venvPython -m app.configure
        if ($LASTEXITCODE -ne 0) { throw 'Local configuration failed.' }
    }
    $backupDir = Join-Path $env:LOCALAPPDATA 'ScamShield\Backups'
    & $venvPython -m app.install --pg-bin (Split-Path $psqlPath) --backup-dir $backupDir
    if ($LASTEXITCODE -ne 0) { throw 'Migration failed. Check the local .env and PostgreSQL service.' }
    Set-Location (Join-Path $projectRoot 'frontend')
    & npm.cmd ci
    if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
    Write-Host 'Setup complete. Start the servers with scripts\start.ps1.'
} finally {
    Pop-Location
}
