# Manual project entry point. No service, scheduled task, or cloud fallback.
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) { throw "Missing project Python: $python" }
    & $python -X utf8 -m local_swarm @args
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $code