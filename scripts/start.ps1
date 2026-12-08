# Keep both local servers attached to the lifetime of this command.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $pythonPath)) { throw 'Run scripts\setup.ps1 first.' }
$backendDir = Join-Path $projectRoot 'backend'
$backendProcess = Start-Process -FilePath $pythonPath -ArgumentList '-m','app.run' -WorkingDirectory $backendDir -NoNewWindow -PassThru
Push-Location (Join-Path $projectRoot 'frontend')
try {
    Push-Location $backendDir
    try {
        & $pythonPath -m app.run --wait-ready
        if ($LASTEXITCODE -ne 0 -or $backendProcess.HasExited) { throw 'The backend did not become ready. Check the database and port.' }
    } finally { Pop-Location }
    & npm.cmd run dev
    if ($LASTEXITCODE -ne 0) { throw 'Frontend exited with an error. Check the port and dependencies.' }
} finally {
    Pop-Location
    if (-not $backendProcess.HasExited) {
        & taskkill.exe /PID $backendProcess.Id /T /F | Out-Null
        $backendProcess.WaitForExit()
    }
    $backendProcess.Dispose()
}
