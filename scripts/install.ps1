# install.ps1 — Central Command (centcom) installer for Windows
#
# What this does:
#   1. Creates ~/.claude/skills/auto-invoke/ and copies skill files into it.
#   2. Copies hooks (userpromptsubmit.ps1, pretooluse.ps1, stop.ps1) to the skills dir.
#   3. Creates ~/.claude/skills/critical-thinking/ and copies SKILL.md.
#   4. Generates an initial patterns.yaml by running discover_skills.py.
#   5. Additively merges the three hook entries into ~/.claude/settings.json.
#      Does NOT overwrite or remove any existing hooks.
#   6. Runs pytest to verify the classifier is healthy.
#
# Usage:
#   pwsh scripts/install.ps1
#   pwsh scripts/install.ps1 -DryRun   # print what would happen, don't write

param(
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$PLUGIN_DIR = $PSScriptRoot | Split-Path -Parent
$SKILL_SRC = "$PLUGIN_DIR/skills/auto-invoke"
$CT_SRC = "$PLUGIN_DIR/skills/critical-thinking"
$SKILL_DST = "$HOME/.claude/skills/auto-invoke"
$CT_DST = "$HOME/.claude/skills/critical-thinking"
$SETTINGS = "$HOME/.claude/settings.json"

function Log([string]$msg) { Write-Host "[centcom] $msg" }
function DryLog([string]$msg) { Write-Host "[centcom DRY-RUN] Would: $msg" }

# ─── 1. Copy skill files ──────────────────────────────────────────────────────
$filesToCopy = @(
    @{ Src = "$SKILL_SRC/classifier.py"; Dst = "$SKILL_DST/classifier.py" }
    @{ Src = "$SKILL_SRC/SKILL.md";      Dst = "$SKILL_DST/SKILL.md" }
    @{ Src = "$SKILL_SRC/PATHFINDER.md"; Dst = "$SKILL_DST/PATHFINDER.md" }
    @{ Src = "$SKILL_SRC/log/README.md"; Dst = "$SKILL_DST/log/README.md" }
    @{ Src = "$SKILL_SRC/tools/discover_skills.py"; Dst = "$SKILL_DST/tools/discover_skills.py" }
    @{ Src = "$SKILL_SRC/tools/add_rule.py";         Dst = "$SKILL_DST/tools/add_rule.py" }
    @{ Src = "$PLUGIN_DIR/skills/auto-invoke/tools/audit.ps1"; Dst = "$SKILL_DST/tools/audit.ps1" }
    @{ Src = "$SKILL_SRC/hooks/userpromptsubmit.ps1"; Dst = "$SKILL_DST/hooks/userpromptsubmit.ps1" }
    @{ Src = "$SKILL_SRC/hooks/pretooluse.ps1";       Dst = "$SKILL_DST/hooks/pretooluse.ps1" }
    @{ Src = "$SKILL_SRC/hooks/stop.ps1";             Dst = "$SKILL_DST/hooks/stop.ps1" }
    @{ Src = "$CT_SRC/SKILL.md";         Dst = "$CT_DST/SKILL.md" }
)

foreach ($f in $filesToCopy) {
    $dstDir = Split-Path $f.Dst -Parent
    if ($DryRun) {
        DryLog "copy $($f.Src) -> $($f.Dst)"
    } else {
        New-Item -ItemType Directory -Path $dstDir -Force | Out-Null
        Copy-Item -Path $f.Src -Destination $f.Dst -Force
        Log "copied $($f.Dst)"
    }
}

# ─── 2. Create log dir ────────────────────────────────────────────────────────
if ($DryRun) {
    DryLog "create $SKILL_DST/log/"
} else {
    New-Item -ItemType Directory -Path "$SKILL_DST/log" -Force | Out-Null
}

# ─── 3. Generate initial patterns.yaml if absent ─────────────────────────────
$patternsDst = "$SKILL_DST/patterns.yaml"
if (-not (Test-Path $patternsDst)) {
    if ($DryRun) {
        DryLog "generate $patternsDst from discover_skills.py + patterns.yaml.template"
    } else {
        # Start with the template
        Copy-Item -Path "$SKILL_SRC/patterns.yaml.template" -Destination $patternsDst -Force
        Log "created $patternsDst from template"
        Log "Run 'python $SKILL_DST/tools/discover_skills.py --write-snapshot' to customise"
        Log "or invoke the auto-invoke SKILL.md setup flow for an interactive interview."
    }
} else {
    Log "patterns.yaml already exists at $patternsDst — not overwriting"
}

# ─── 4. Merge hooks into settings.json ───────────────────────────────────────
if (-not (Test-Path $SETTINGS)) {
    if ($DryRun) {
        DryLog "create $SETTINGS with base structure"
    } else {
        @{ hooks = @{} } | ConvertTo-Json -Depth 5 | Set-Content $SETTINGS -Encoding UTF8
        Log "created $SETTINGS"
    }
}

$hookCommands = @{
    UserPromptSubmit = "powershell -ExecutionPolicy Bypass -File `"$SKILL_DST/hooks/userpromptsubmit.ps1`""
    PreToolUse       = "powershell -ExecutionPolicy Bypass -File `"$SKILL_DST/hooks/pretooluse.ps1`""
    Stop             = "powershell -ExecutionPolicy Bypass -File `"$SKILL_DST/hooks/stop.ps1`""
}
$hookTimeouts = @{ UserPromptSubmit = 10; PreToolUse = 5; Stop = 10 }

if ($DryRun) {
    foreach ($evt in $hookCommands.Keys) {
        DryLog "add $evt hook: $($hookCommands[$evt])"
    }
} else {
    $settings = Get-Content $SETTINGS -Raw | ConvertFrom-Json
    if (-not $settings.hooks) {
        $settings | Add-Member -MemberType NoteProperty -Name hooks -Value ([PSCustomObject]@{})
    }

    foreach ($evt in $hookCommands.Keys) {
        $cmd = $hookCommands[$evt]
        $timeout = $hookTimeouts[$evt]

        if (-not $settings.hooks.$evt) {
            $settings.hooks | Add-Member -MemberType NoteProperty -Name $evt -Value @() -Force
        }

        # Check if our hook is already registered (avoid duplicates)
        $alreadyRegistered = $false
        foreach ($group in $settings.hooks.$evt) {
            foreach ($h in $group.hooks) {
                if ($h.command -like "*userpromptsubmit.ps1*" -or
                    $h.command -like "*pretooluse.ps1*" -or
                    $h.command -like "*stop.ps1*") {
                    $alreadyRegistered = $true
                    break
                }
            }
        }

        if (-not $alreadyRegistered) {
            $newEntry = @{
                hooks = @(
                    @{
                        type    = "command"
                        shell   = "powershell"
                        command = $cmd
                        timeout = $timeout
                    }
                )
            }
            $settings.hooks.$evt += $newEntry
            Log "registered $evt hook"
        } else {
            Log "$evt hook already registered — skipping"
        }
    }

    $settings | ConvertTo-Json -Depth 10 | Set-Content $SETTINGS -Encoding UTF8
    Log "settings.json updated"
}

# ─── 5. Run pytest ────────────────────────────────────────────────────────────
if (-not $DryRun) {
    Log "running pytest..."
    $testDir = "$SKILL_DST/tests"
    if (-not (Test-Path $testDir)) {
        # Copy tests alongside the skill
        New-Item -ItemType Directory -Path $testDir -Force | Out-Null
        Copy-Item -Path "$SKILL_SRC/tests/test_classifier.py" -Destination "$testDir/test_classifier.py" -Force
    }
    $result = python -m pytest $testDir -v --tb=short 2>&1
    Write-Host $result
    if ($LASTEXITCODE -ne 0) {
        Log "WARNING: pytest reported failures. Review above output."
    } else {
        Log "pytest passed"
    }
}

Log "Central Command installed. Hook into your next Claude Code session to activate."
Log "To verify: run 'powershell -File $SKILL_DST/tools/audit.ps1 -Last 5' after a session."
