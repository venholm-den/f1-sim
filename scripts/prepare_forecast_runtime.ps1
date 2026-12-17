param(
    [Parameter(Mandatory = $true)]
    [string]$RuntimePath,
    [Parameter(Mandatory = $true)]
    [string[]]$InspectionReport,
    [string]$GridCandidate,
    [string[]]$AdditionalSourceFiles = @()
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
$RuntimeRoot = [System.IO.Path]::GetFullPath($RuntimePath)
$ProjectPrefix = $ProjectRoot.TrimEnd('\') + '\'
if ($RuntimeRoot -eq $ProjectRoot -or $RuntimeRoot.StartsWith($ProjectPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Choose a new runtime folder outside the development checkout.'
}
if (Test-Path -LiteralPath $RuntimeRoot) {
    throw 'The runtime folder already exists. Choose a new version; never overwrite a sealed runtime.'
}
foreach ($Path in @($Python) + $InspectionReport + @($GridCandidate | Where-Object { $_ })) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        throw "Required rollout input is missing: $Path"
    }
}
$Reports = @($InspectionReport | ForEach-Object { (Resolve-Path -LiteralPath $_).Path })
$RenewArgs = @('--renew-existing', '--inspected-reports') + $Reports
if ($GridCandidate) {
    $RenewArgs += @('--grid-candidate', (Resolve-Path -LiteralPath $GridCandidate).Path)
}

# Include explicitly selected, non-ignored source that has not been committed yet.
$TrackedFiles = & git -C $ProjectRoot ls-files
if ($LASTEXITCODE -ne 0) { throw 'Cannot enumerate tracked source files.' }
# Explicit allowlist for the pre-lock task and its source dependencies.
$Required = @(
    'scripts/fantasy_prelock.py', 'scripts/fp3_fantasy_shadow.py',
    'scripts/practice_grid_trial.py', 'scripts/prelock_fantasy_backtest.py',
    'scripts/fantasy_season_scorecard.py', 'src/app_services/fantasy_decisions.py',
    'src/fantasy_draws.py', 'src/fantasy_stability.py', 'src/fantasy_seed_checks.py',
    'src/data_sources/f1_timetable.py'
)
$RequiredUntracked = @($Required | Where-Object { $_ -cnotin $TrackedFiles })
$AdditionalSourceFiles = @(($AdditionalSourceFiles + $RequiredUntracked) | Sort-Object -Unique)
if ($AdditionalSourceFiles.Count) {
    $UntrackedFiles = & git -C $ProjectRoot ls-files --others --exclude-standard
    if ($LASTEXITCODE -ne 0) { throw 'Cannot enumerate untracked source files.' }
    foreach ($Relative in $AdditionalSourceFiles) {
        if ($Relative -cnotmatch '^(src/|scripts/)[A-Za-z0-9_/]+\.py$' -or $Relative -cnotin $UntrackedFiles) {
            throw "Additional source must be an explicitly named non-ignored Python file: $Relative"
        }
    }
}
New-Item -ItemType Directory -Path $RuntimeRoot | Out-Null
foreach ($Relative in @($TrackedFiles) + $AdditionalSourceFiles) {
    if ($Relative -notmatch '^(src/|scripts/|portable_app/|config/|assets/|matlab/|main\.py$|requirements(-dev)?\.txt$|LICENSE$)') { continue }
    $Source = Join-Path $ProjectRoot $Relative
    if (-not (Test-Path -LiteralPath $Source -PathType Leaf)) { continue }
    $Destination = Join-Path $RuntimeRoot $Relative
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Destination) | Out-Null
    Copy-Item -LiteralPath $Source -Destination $Destination
}
foreach ($Name in @('prediction_trials.json', 'stage_ensemble_shadow.json', 'classification_checks.json', 'fia_sync.json', 'form_shadow.json')) {
    $Source = Join-Path $ProjectRoot "config\$Name"
    if (Test-Path -LiteralPath $Source) {
        Copy-Item -LiteralPath $Source -Destination (Join-Path $RuntimeRoot "config\$Name")
    }
}
foreach ($Name in @('data', 'outputs')) {
    New-Item -ItemType Junction -Path (Join-Path $RuntimeRoot $Name) -Target (Join-Path $ProjectRoot $Name) | Out-Null
}

Push-Location $RuntimeRoot
try {
    # Import the packaged modules, never checkout scripts against stale libraries.
    & $Python -B -c "from scripts import auto_forecast, fantasy_prelock, fp3_fantasy_shadow, practice_grid_trial, prelock_fantasy_backtest, fantasy_season_scorecard, audit_qualifying_classifications; from src.fantasy_market import fantasy_lock_session"
    if ($LASTEXITCODE -ne 0) { throw 'Runtime task dependency check failed before suite registration.' }
    & $Python -m scripts.prediction_trials @RenewArgs
    if ($LASTEXITCODE -ne 0) { throw 'Suite renewal failed; the scheduled task was not changed.' }
    & $Python -m scripts.forecast_runtime seal --workspace $ProjectRoot
    if ($LASTEXITCODE -ne 0) { throw 'Runtime sealing failed; the scheduled task was not changed.' }
    & $Python -m scripts.forecast_runtime verify
    if ($LASTEXITCODE -ne 0) { throw 'Runtime verification failed; the scheduled task was not changed.' }
} finally {
    Pop-Location
}
Write-Output "Verified runtime: $RuntimeRoot"
Write-Output 'Task routing is a separate deployment step. Preserve its trigger, options and original XML.'
