# uninstall.ps1 — Remove Central Command hooks from settings.json (Windows)
#
# What this does:
#   - Removes the three centcom hook entries from ~/.claude/settings.json.
#   - Does NOT delete skill files or log files — those are yours to keep.
#   - Does NOT touch any other hooks in settings.json.
#
# Usage:
#   pwsh scripts/uninstall.ps1
#   pwsh scripts/uninstall.ps1 -DryRun

param([switch]$DryRun)

$ErrorActionPreference = 'Stop'
$SETTINGS = "$HOME/.claude/settings.json"

function Log([string]$msg) { Write-Host "[centcom] $msg" }

if (-not (Test-Path $SETTINGS)) {
    Log "settings.json not found at $SETTINGS — nothing to do"
    exit 0
}

$MARKERS = @("userpromptsubmit.ps1", "pretooluse.ps1", "stop.ps1")

if ($DryRun) {
    Write-Host "[centcom DRY-RUN] Would remove hook entries matching: $($MARKERS -join ', ')"
    exit 0
}

$settings = Get-Content $SETTINGS -Raw | ConvertFrom-Json

foreach ($evt in @("UserPromptSubmit", "PreToolUse", "Stop")) {
    if (-not $settings.hooks.$evt) { continue }
    $before = $settings.hooks.$evt.Count
    $settings.hooks.$evt = @(
        $settings.hooks.$evt | Where-Object {
            $group = $_
            $hasOurHook = $false
            foreach ($h in $group.hooks) {
                foreach ($marker in $MARKERS) {
                    if ($h.command -like "*$marker*") {
                        $hasOurHook = $true
                        break
                    }
                }
            }
            -not $hasOurHook
        }
    )
    $after = $settings.hooks.$evt.Count
    if ($before -ne $after) {
        Log "removed $($before - $after) centcom hook(s) from $evt"
    }
}

$settings | ConvertTo-Json -Depth 10 | Set-Content $SETTINGS -Encoding UTF8
Log "settings.json updated — centcom hooks removed"
Log "Log files remain at ~/.claude/skills/auto-invoke/log/ — delete manually if desired"
