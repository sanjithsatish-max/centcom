# UserPromptSubmit hook for auto-invoke
#
# Reads the user's prompt from stdin JSON, runs classifier.py, and emits
# a hookSpecificOutput with additionalContext containing the cooperative
# directive that forces the matched skill/agent invocations.
#
# Fail-open: any error logs to log/errors.jsonl and passes the prompt through
# unmodified. Never blocks the user because of a hook bug.

$ErrorActionPreference = 'Continue'
$skillRoot = "$HOME/.claude/skills/auto-invoke"
$logDir = "$skillRoot/log"
$errLog = "$logDir/errors.jsonl"
$classLog = "$logDir/classifications.jsonl"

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
    $prompt = $data.prompt
    if (-not $prompt) { exit 0 }

    # Run the classifier. Quote the prompt to survive special chars.
    $promptArg = $prompt -replace '"', '\"'
    $result = (python "$skillRoot/classifier.py" --prompt $promptArg 2>$null | Out-String).Trim()
    if (-not $result) {
        Write-ErrLog "classifier-empty" "classifier returned empty stdout"
        exit 0
    }

    $parsed = $result | ConvertFrom-Json -ErrorAction Stop

    # Always log the classification (even if no rule matched)
    $classEntry = @{
        ts = (Get-Date -Format "o")
        session = $data.session_id
        prompt_preview = $prompt.Substring(0, [Math]::Min(120, $prompt.Length))
        matched_rules = $parsed.matched_rules
        forces = $parsed.forces
    } | ConvertTo-Json -Compress -Depth 4
    Add-Content -Path $classLog -Value $classEntry -Encoding UTF8

    # If no rules matched, no directive to inject — exit silently.
    if (-not $parsed.directive) { exit 0 }

    # Emit the cooperative directive as additionalContext.
    $out = @{
        hookSpecificOutput = @{
            hookEventName = "UserPromptSubmit"
            additionalContext = $parsed.directive
        }
    } | ConvertTo-Json -Compress -Depth 5
    Write-Output $out
    exit 0
}
catch {
    Write-ErrLog "hook-crash" $_.Exception.Message
    # Fail open. Do not output anything.
    exit 0
}
