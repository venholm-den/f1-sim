param([Parameter(Mandatory)][string]$Task, [Parameter(Mandatory)][string]$PromptText,
      [Parameter(Mandatory)][string]$OutputFolder)
$ErrorActionPreference = 'Stop'
$dir = (New-Item -ItemType Directory -Path $OutputFolder).FullName
$record = [ordered]@{ task=$Task; status='Starting'; model='Pending'; started=(Get-Date -Format o); updated=''; outputTokens=0 }
function Write-ClaudeProgress {
    $record.updated = Get-Date -Format o
    $file = Join-Path $dir 'status.json'
    $json = $record | ConvertTo-Json
    # A monitor or indexer may briefly hold the file open on Windows.
    for ($attempt = 0; $attempt -lt 6; $attempt++) {
        try {
            [IO.File]::WriteAllText($file, $json)
            return
        } catch [IO.IOException] {
            Start-Sleep -Milliseconds 100
        }
    }
    Write-Warning "Could not refresh $file"
}
Write-ClaudeProgress
Push-Location -LiteralPath "$env:WINDIR\Temp"
try {
    $PromptText | claude -p --tools "" --strict-mcp-config --no-session-persistence --setting-sources user --output-format stream-json --verbose |
        ForEach-Object {
            $msg = $_ | ConvertFrom-Json
            if ($msg.type -eq 'system' -and $msg.subtype -eq 'init') {
                $record.model = $msg.model
                $record.status = 'Running'
            } elseif ($msg.type -eq 'assistant') {
                $record.model = $msg.message.model
                $record.outputTokens = $msg.message.usage.output_tokens
            } elseif ($msg.type -eq 'result') {
                $record.status = if ($msg.is_error) {'Error'} else {'Completed'}
                if ($msg.modelUsage) { $record.model = $msg.modelUsage.PSObject.Properties.Name -join ', ' }
                $record.outputTokens = $msg.usage.output_tokens
                $msg.result | Set-Content -LiteralPath (Join-Path $dir 'answer.md') -Encoding utf8
            }
            Write-ClaudeProgress
        }
    if ($LASTEXITCODE -ne 0 -or $record.status -ne 'Completed') { throw 'Claude did not return a successful result' }
} catch {
    $record.status = 'Error'
    Write-ClaudeProgress
    throw
} finally {
    Pop-Location
}
$record | ConvertTo-Json