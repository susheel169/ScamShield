[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$venvBin = Join-Path $projectRoot '.venv\Scripts'
$beforePath = $env:Path
Push-Location $projectRoot
try {
    if (-not (Test-Path (Join-Path $venvBin 'python.exe'))) { throw 'Run scripts\setup.ps1 first.' }
    $env:Path = "$venvBin;$beforePath"
    Set-Location (Join-Path $projectRoot 'backend')
    & python.exe -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw 'Backend tests failed.' }
    Set-Location (Join-Path $projectRoot 'frontend')
    & npm.cmd run lint
    if ($LASTEXITCODE -ne 0) { throw 'Frontend lint failed.' }
    & npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Type check or build failed.' }
    if (-not $env:PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH) {
        & npx.cmd playwright install chromium
        if ($LASTEXITCODE -ne 0) { throw 'Chromium installation failed.' }
    }
    & npm.cmd run test:e2e
    if ($LASTEXITCODE -ne 0) { throw 'Browser tests failed.' }
    Write-Host 'Verification passed.'
} finally {
    $env:Path = $beforePath
    Pop-Location
}
