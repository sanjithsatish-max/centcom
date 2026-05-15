# audit.ps1 — query the auto-invoke logs
#
# Usage:
#   audit.ps1 -Last 10                       # last 10 classifications
#   audit.ps1 -Prompt "plan something"       # trace what the classifier would decide
#   audit.ps1 -Errors                        # last 20 errors
#   audit.ps1 -Session <session_id>          # everything from one session

param(
    [int]$Last = 0,
    [string]$Prompt = "",
    [switch]$Errors,
    [string]$Session = ""
)

$skillRoot = "$HOME/.claude/skills/auto-invoke"
$classLog = "$skillRoot/log/classifications.jsonl"
$invLog = "$skillRoot/log/invocations.jsonl"
$errLog = "$skillRoot/log/errors.jsonl"

function Show-Last([string]$path, [int]$n, [string]$label) {
    if (-not (Test-Path $path)) {
        Write-Output "($label log empty)"
        return
    }
    Write-Output "=== $label (last $n) ==="
    Get-Content $path -Tail $n -Encoding utf8 | ForEach-Object {
        try {
            $e = $_ | ConvertFrom-Json
            $ts = $e.ts
            if ($label -eq "classifications") {
                $rules = if ($e.matched_rules) { ($e.matched_rules -join ",") } else { "(none)" }
                $forces = if ($e.forces) { ($e.forces -join ",") } else { "(none)" }
                $preview = $e.prompt_preview
                Write-Output "[$ts] rules=[$rules] forces=[$forces] prompt='$preview'"
            } elseif ($label -eq "invocations") {
                Write-Output "[$ts] event=$($e.event) tool=$($e.tool) session=$($e.session)"
            } elseif ($label -eq "errors") {
                Write-Output "[$ts] stage=$($e.stage) msg=$($e.msg)"
            }
        } catch {
            Write-Output "(malformed line: $_)"
        }
    }
}

if ($Prompt) {
    Write-Output "=== classifier trace for: '$Prompt' ==="
    python "$skillRoot/classifier.py" --prompt $Prompt
    exit 0
}

if ($Errors) {
    Show-Last $errLog 20 "errors"
    exit 0
}

if ($Session) {
    Write-Output "=== session $Session ==="
    Write-Output "--- classifications ---"
    if (Test-Path $classLog) {
        Get-Content $classLog -Encoding utf8 | ForEach-Object {
            try {
                $e = $_ | ConvertFrom-Json
                if ($e.session -eq $Session) { Write-Output $_ }
            } catch { }
        }
    }
    Write-Output "--- invocations ---"
    if (Test-Path $invLog) {
        Get-Content $invLog -Encoding utf8 | ForEach-Object {
            try {
                $e = $_ | ConvertFrom-Json
                if ($e.session -eq $Session) { Write-Output $_ }
            } catch { }
        }
    }
    exit 0
}

if ($Last -le 0) { $Last = 10 }
Show-Last $classLog $Last "classifications"
Write-Output ""
Show-Last $invLog $Last "invocations"
