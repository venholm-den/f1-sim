<#
.SYNOPSIS
Registers the Fantasy pre-lock poller task for a sealed forecast runtime.

.DESCRIPTION
The poller runs `forecast_runtime prelock --tick --discord` every two minutes.
Each run exits at once unless a Fantasy lock is less than 90 minutes away, so it
is safe to leave on all season. Inside that window it freezes T1, T2 and T3
between 20 and 15 minutes before lock and sends the moves post and the lock
reminder when they are due. The hourly forecast task is not changed here.

Any existing task of the same name is exported first to
outputs\model_rollout\<stamp>-fantasy-prelock\, together with the new
definition. -Remove exports the task and then unregisters it.

It runs pythonw.exe, so no console window flashes up every two minutes.
The runtime check accepts it beside the python.exe the runtime was sealed with.
#>
param(
    [string]$RuntimePath,
    [string]$EnvFile = 'C:\code_project\f1-sim\.env.automation',
    [string]$TaskName = 'F1 Sim - Fantasy Pre-lock',
    [ValidateRange(1, 5)]
    [int]$IntervalMinutes = 2,
    [switch]$Disabled,
    [switch]$Remove
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
$Stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$Backup = Join-Path $ProjectRoot "outputs\model_rollout\$Stamp-fantasy-prelock"

$Existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($Existing) {
    if ($Existing.State -eq 'Running') { throw "$TaskName is running. Try again in a minute." }
    New-Item -ItemType Directory -Force $Backup | Out-Null
    Export-ScheduledTask -TaskName $TaskName | Out-File -Encoding utf8 (Join-Path $Backup 'task-before.xml')
}
if ($Remove) {
    if ($Existing) { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false; "Removed $TaskName. Backup: $Backup" }
    else { "$TaskName is not installed." }
    return
}

if (-not $RuntimePath) { throw 'Give -RuntimePath, the sealed runtime folder.' }
$Runtime = (Resolve-Path -LiteralPath $RuntimePath).Path
if ($Runtime.TrimEnd('\') -eq $ProjectRoot.TrimEnd('\')) {
    throw 'Point the task at a sealed runtime, not the development checkout.'
}
if (-not (Test-Path -LiteralPath (Join-Path $Runtime 'forecast-runtime.json'))) {
    throw 'That folder has no forecast-runtime.json. Seal it first.'
}
# Older runtimes have the deadline check but cannot send the alerts.
if (-not (Select-String -LiteralPath (Join-Path $Runtime 'scripts\fantasy_prelock.py') -Pattern '^def poll\(' -Quiet)) {
    throw 'This runtime predates the pre-lock alerts. Seal a newer one.'
}
if (-not (Test-Path -LiteralPath $EnvFile -PathType Leaf)) { throw "Environment file not found: $EnvFile" }

Push-Location $Runtime
try {
    & $Python -m scripts.forecast_runtime verify
    if ($LASTEXITCODE -ne 0) { throw 'The runtime failed verification.' }
} finally { Pop-Location }

$Pythonw = Join-Path $ProjectRoot '.venv\Scripts\pythonw.exe'
$Arguments = "-m scripts.forecast_runtime prelock --tick --discord --env-file `"$EnvFile`""
$Action = New-ScheduledTaskAction -Execute $Pythonw -Argument $Arguments -WorkingDirectory $Runtime
$Start = (Get-Date).Date.AddMinutes(1)
$Trigger = New-ScheduledTaskTrigger -Once -At $Start -RepetitionInterval (New-TimeSpan -Minutes $IntervalMinutes)
# Interactive, like the hourly task, so no password is stored.
$Principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive
# A missed poll is not caught up: the next one is at most two minutes away.
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -WakeToRun
$Settings.Enabled = -not $Disabled
$Description = 'Freezes the Fantasy teams 20 to 15 minutes before lock and sends the moves post and lock reminder. Exits at once outside the 90 minutes before a lock.'

New-Item -ItemType Directory -Force $Backup | Out-Null
Register-ScheduledTask -TaskName $TaskName -Description $Description -Action $Action -Trigger $Trigger `
    -Principal $Principal -Settings $Settings -Force | Out-Null
Export-ScheduledTask -TaskName $TaskName | Out-File -Encoding utf8 (Join-Path $Backup 'task-after.xml')
$State = (Get-ScheduledTask -TaskName $TaskName).State
"Installed $TaskName ($State), every $IntervalMinutes minutes, from $Runtime. Backup: $Backup"
