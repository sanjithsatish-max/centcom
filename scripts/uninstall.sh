#!/usr/bin/env bash
# uninstall.sh — Remove Central Command hooks from settings.json (macOS/Linux)
#
# What this does:
#   - Removes the three centcom hook entries from ~/.claude/settings.json.
#   - Does NOT delete skill files or log files — those are yours to keep.
#   - Does NOT touch any other hooks in settings.json.
#
# Usage:
#   bash scripts/uninstall.sh
#   bash scripts/uninstall.sh --dry-run

set -euo pipefail

SETTINGS="${HOME}/.claude/settings.json"
DRY_RUN=false
[[ "${1:-}" == "--dry-run" ]] && DRY_RUN=true

log() { echo "[centcom] $*"; }

if [[ ! -f "$SETTINGS" ]]; then
    log "settings.json not found at $SETTINGS — nothing to do"
    exit 0
fi

if $DRY_RUN; then
    echo "[centcom DRY-RUN] Would remove hook entries matching: userpromptsubmit.sh, pretooluse.sh, stop.sh"
    exit 0
fi

python3 - <<'PYEOF'
import json, sys
from pathlib import Path

settings_path = Path.home() / ".claude" / "settings.json"
settings = json.loads(settings_path.read_text())

markers = ["userpromptsubmit.sh", "pretooluse.sh", "stop.sh",
           "userpromptsubmit.ps1", "pretooluse.ps1", "stop.ps1"]

for event in ["UserPromptSubmit", "PreToolUse", "Stop"]:
    groups = settings.get("hooks", {}).get(event, [])
    before = len(groups)
    filtered = [
        g for g in groups
        if not any(
            any(marker in h.get("command", "") for marker in markers)
            for h in g.get("hooks", [])
        )
    ]
    after = len(filtered)
    if before != after:
        settings["hooks"][event] = filtered
        print(f"[centcom] removed {before - after} centcom hook(s) from {event}")

settings_path.write_text(json.dumps(settings, indent=2, ensure_ascii=False))
print("[centcom] settings.json updated — centcom hooks removed")
print("[centcom] Log files remain at ~/.claude/skills/auto-invoke/log/ — delete manually if desired")
PYEOF
