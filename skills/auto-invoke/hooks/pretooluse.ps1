# PreToolUse hook for auto-invoke
#
# Currently WARN-ONLY: logs a note to invocations.jsonl when a destructive
# tool fires without prerequisite skills having been invoked this session.
# Does NOT block. Promote to blocking once the catalog stabilizes.
#
# Fail-open on any error — never blocks the user because of hook bugs.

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
    if (-not $raw) { exit 0 }
    $data = $raw | ConvertFrom-Json -ErrorAction Stop
    $toolName = $data.tool_name
    if (-not $toolName) { exit 0 }

    # Only watch destructive tools for now.
    $destructive = @("Edit", "Write", "Bash", "PowerShell", "NotebookEdit")
    if ($toolName -notin $destructive) { exit 0 }

    # Log every destructive tool use so audit.ps1 can correlate against classifications.
    $entry = @{
        ts = (Get-Date -Format "o")
        session = $data.session_id
        event = "tool-use"
        tool = $toolName
    } | ConvertTo-Json -Compress -Depth 3
    Add-Content -Path $invLog -Value $entry -Encoding UTF8

    # Warn-only mode: no decision/block emitted.
    # When promoting to blocking, scan invocations.jsonl for this session and emit
    #   {"decision": "block", "reason": "..."} if a required skill hasn't fired.
    exit 0
}
catch {
    Write-ErrLog "pretooluse-crash" $_.Exception.Message
    exit 0
}
