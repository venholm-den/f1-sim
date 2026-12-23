# Local Claude Code work log for calls launched through claude_status.ps1.
param([switch]$Once)
$root = Join-Path $PSScriptRoot '..\outputs\swarm55'
do {
    $jobs = foreach ($file in Get-ChildItem -LiteralPath $root -Filter status.json -Recurse -File) {
        try {
            $job = Get-Content -Raw -LiteralPath $file.FullName | ConvertFrom-Json -ErrorAction Stop
            if ($job.task) {
                [pscustomobject]@{
                    Started = ([datetimeoffset]$job.started).ToLocalTime().ToString('yyyy-MM-dd HH:mm:ss')
                    Task = $job.task
                    Model = $job.model
                    Status = $job.status
                    Tokens = $job.outputTokens
                }
            }
        } catch { continue }
    }
    if (-not $Once) { Clear-Host }
    $jobs | Sort-Object Started -Descending | Format-Table -AutoSize -Wrap
    if (-not $Once) { Start-Sleep -Seconds 2 }
} until ($Once)
