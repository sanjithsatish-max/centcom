#!/usr/bin/env bash
# install.sh — Central Command (centcom) installer for macOS/Linux
#
# What this does:
#   1. Creates ~/.claude/skills/auto-invoke/ and copies skill files into it.
#   2. Copies hooks (userpromptsubmit.sh, pretooluse.sh, stop.sh) to the skills dir.
#   3. Creates ~/.claude/skills/critical-thinking/ and copies SKILL.md.
#   4. Generates an initial patterns.yaml from the template.
#   5. Additively merges the three hook entries into ~/.claude/settings.json.
#      Does NOT overwrite or remove any existing hooks.
#   6. Makes hook scripts executable.
#   7. Runs pytest to verify the classifier is healthy.
#
# Usage:
#   bash scripts/install.sh
#   bash scripts/install.sh --dry-run   # print what would happen, don't write

set -euo pipefail

PLUGIN_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILL_SRC="${PLUGIN_DIR}/skills/auto-invoke"
CT_SRC="${PLUGIN_DIR}/skills/critical-thinking"
SKILL_DST="${HOME}/.claude/skills/auto-invoke"
CT_DST="${HOME}/.claude/skills/critical-thinking"
SETTINGS="${HOME}/.claude/settings.json"

DRY_RUN=false
[[ "${1:-}" == "--dry-run" ]] && DRY_RUN=true

log()     { echo "[centcom] $*"; }
drylog()  { echo "[centcom DRY-RUN] Would: $*"; }

copy_file() {
    local src="$1" dst="$2"
    if $DRY_RUN; then
        drylog "copy $src -> $dst"
    else
        mkdir -p "$(dirname "$dst")"
        cp "$src" "$dst"
        log "copied $dst"
    fi
}

# ─── 1. Copy skill files ──────────────────────────────────────────────────────
copy_file "${SKILL_SRC}/classifier.py"           "${SKILL_DST}/classifier.py"
copy_file "${SKILL_SRC}/SKILL.md"                "${SKILL_DST}/SKILL.md"
copy_file "${SKILL_SRC}/PATHFINDER.md"           "${SKILL_DST}/PATHFINDER.md"
copy_file "${SKILL_SRC}/log/README.md"           "${SKILL_DST}/log/README.md"
copy_file "${SKILL_SRC}/tools/discover_skills.py" "${SKILL_DST}/tools/discover_skills.py"
copy_file "${SKILL_SRC}/tools/add_rule.py"        "${SKILL_DST}/tools/add_rule.py"
copy_file "${PLUGIN_DIR}/skills/auto-invoke/tools/audit.sh" "${SKILL_DST}/tools/audit.sh"
copy_file "${PLUGIN_DIR}/hooks/unix/userpromptsubmit.sh" "${SKILL_DST}/hooks/userpromptsubmit.sh"
copy_file "${PLUGIN_DIR}/hooks/unix/pretooluse.sh"        "${SKILL_DST}/hooks/pretooluse.sh"
copy_file "${PLUGIN_DIR}/hooks/unix/stop.sh"              "${SKILL_DST}/hooks/stop.sh"
copy_file "${CT_SRC}/SKILL.md"                   "${CT_DST}/SKILL.md"

# ─── 2. Create log dir ────────────────────────────────────────────────────────
if $DRY_RUN; then
    drylog "create ${SKILL_DST}/log/"
else
    mkdir -p "${SKILL_DST}/log"
fi

# ─── 3. Make scripts executable ──────────────────────────────────────────────
if $DRY_RUN; then
    drylog "chmod +x ${SKILL_DST}/hooks/*.sh ${SKILL_DST}/tools/audit.sh"
else
    chmod +x "${SKILL_DST}/hooks/userpromptsubmit.sh" \
             "${SKILL_DST}/hooks/pretooluse.sh" \
             "${SKILL_DST}/hooks/stop.sh" \
             "${SKILL_DST}/tools/audit.sh"
    log "hook scripts made executable"
fi

# ─── 4. Generate initial patterns.yaml if absent ─────────────────────────────
PATTERNS_DST="${SKILL_DST}/patterns.yaml"
if [[ ! -f "$PATTERNS_DST" ]]; then
    if $DRY_RUN; then
        drylog "generate $PATTERNS_DST from patterns.yaml.template"
    else
        cp "${SKILL_SRC}/patterns.yaml.template" "$PATTERNS_DST"
        log "created $PATTERNS_DST from template"
        log "Run 'python3 ${SKILL_DST}/tools/discover_skills.py --write-snapshot' to customize"
        log "or invoke the auto-invoke SKILL.md setup flow for an interactive interview."
    fi
else
    log "patterns.yaml already exists at $PATTERNS_DST — not overwriting"
fi

# ─── 5. Merge hooks into settings.json ───────────────────────────────────────
if [[ ! -f "$SETTINGS" ]]; then
    if $DRY_RUN; then
        drylog "create $SETTINGS with base structure"
    else
        mkdir -p "$(dirname "$SETTINGS")"
        echo '{"hooks":{}}' > "$SETTINGS"
        log "created $SETTINGS"
    fi
fi

if $DRY_RUN; then
    drylog "add UserPromptSubmit hook: bash ${SKILL_DST}/hooks/userpromptsubmit.sh"
    drylog "add PreToolUse hook: bash ${SKILL_DST}/hooks/pretooluse.sh"
    drylog "add Stop hook: bash ${SKILL_DST}/hooks/stop.sh"
else
    # Python-based additive merge (avoids jq dep, handles all edge cases)
    python3 - <<PYEOF
import json, sys
from pathlib import Path

settings_path = Path("${SETTINGS}")
skill_dst = "${SKILL_DST}"

try:
    settings = json.loads(settings_path.read_text())
except Exception:
    settings = {}

if "hooks" not in settings or not isinstance(settings["hooks"], dict):
    settings["hooks"] = {}

hooks_to_add = {
    "UserPromptSubmit": {
        "command": f"bash \"{skill_dst}/hooks/userpromptsubmit.sh\"",
        "timeout": 10,
        "marker": "userpromptsubmit.sh",
    },
    "PreToolUse": {
        "command": f"bash \"{skill_dst}/hooks/pretooluse.sh\"",
        "timeout": 5,
        "marker": "pretooluse.sh",
    },
    "Stop": {
        "command": f"bash \"{skill_dst}/hooks/stop.sh\"",
        "timeout": 10,
        "marker": "stop.sh",
    },
}

for event, cfg in hooks_to_add.items():
    existing_groups = settings["hooks"].get(event, [])
    already_registered = any(
        cfg["marker"] in h.get("command", "")
        for group in existing_groups
        for h in group.get("hooks", [])
    )
    if not already_registered:
        new_group = {"hooks": [{"type": "command", "command": cfg["command"], "timeout": cfg["timeout"]}]}
        settings["hooks"].setdefault(event, [])
        settings["hooks"][event].append(new_group)
        print(f"[centcom] registered {event} hook")
    else:
        print(f"[centcom] {event} hook already registered — skipping")

settings_path.write_text(json.dumps(settings, indent=2, ensure_ascii=False))
print("[centcom] settings.json updated")
PYEOF
fi

# ─── 6. Run pytest ────────────────────────────────────────────────────────────
if ! $DRY_RUN; then
    log "running pytest..."
    TEST_DIR="${SKILL_DST}/tests"
    if [[ ! -d "$TEST_DIR" ]]; then
        mkdir -p "$TEST_DIR"
        cp "${SKILL_SRC}/tests/test_classifier.py" "${TEST_DIR}/test_classifier.py"
    fi
    python3 -m pytest "$TEST_DIR" -v --tb=short || {
        log "WARNING: pytest reported failures. Review above output."
    }
fi

log "Central Command installed. Start a new Claude Code session to activate."
log "To verify: bash ${SKILL_DST}/tools/audit.sh --last 5 (after a session)"
