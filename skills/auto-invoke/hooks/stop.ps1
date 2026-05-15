# Stop hook for auto-invoke
#
# At session end: if >N destructive tool uses occurred without /graphify or /save
# being invoked this session, append a reminder via systemMessage.
#
# Fail-open on any error.

$ErrorActionPreference = 'Continue'
$skillRoot = "$HOME/.claude/skills/auto-invoke"
$logDir = "$skillRoot/log"
$errLog = "$logDir/errors.jsonl"
$invLog = "$logDir/invocations.jsonl"

function Write-ErrLog([string]$stage, [string]$msg) {
    try {
        $entry = @{ ts = (Get-Date -Format "o"); event = "error"; stage = $stage; msg = $msg } | ConvertTo-Json -Compress -Depth 3
        Add-Content -Path $errLog -Value $entry -Encoding UTF8
    } catch { }
}

try {
    $raw = [System.Console]::In.ReadToEnd()
    if (-not $raw) {
        Write-Output '{"systemMessage": "Session complete."}'
        exit 0
    }
    $data = $raw | ConvertFrom-Json -ErrorAction Stop
    $sessionId = $data.session_id
    if (-not $sessionId) {
        Write-Output '{"systemMessage": "Session complete."}'
        exit 0
    }

    # Count tool uses for this session from invocations.jsonl
    $editCount = 0
    if (Test-Path $invLog) {
        Get-Content $invLog -Encoding utf8 | ForEach-Object {
            try {
                $e = $_ | ConvertFrom-Json
                if ($e.session -eq $sessionId -and $e.event -eq "tool-use") {
                    $editCount++
                }
            } catch { }
        }
    }

    $reminders = @()
    if ($editCount -gt 5) {
        $reminders += "($editCount tool uses this session) consider /graphify to extract structure, /save to log the session"
    }

    if ($reminders.Count -eq 0) {
        Write-Output '{"systemMessage": "Session complete."}'
        exit 0
    }

    $msg = "Session complete. " + ($reminders -join " | ")
    $out = @{ systemMessage = $msg } | ConvertTo-Json -Compress -Depth 3
    Write-Output $out
    exit 0
}
catch {
    Write-ErrLog "stop-crash" $_.Exception.Message
    exit 0
}
