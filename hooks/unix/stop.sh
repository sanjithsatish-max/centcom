#!/usr/bin/env bash
# Stop hook for auto-invoke (macOS/Linux)
#
# At session end: if >N destructive tool uses occurred this session without
# /graphify or /save being invoked, append a reminder via systemMessage.
#
# Fail-open on any error.

set -uo pipefail

SKILL_ROOT="${HOME}/.claude/skills/auto-invoke"
LOG_DIR="${SKILL_ROOT}/log"
ERR_LOG="${LOG_DIR}/errors.jsonl"
INV_LOG="${LOG_DIR}/invocations.jsonl"

mkdir -p "$LOG_DIR"

write_err_log() {
    local stage="$1"
    local msg="$2"
    local ts
    ts=$(date -u +"%Y-%m-%dT%H:%M:%SZ" 2>/dev/null || echo "")
    printf '{"ts":"%s","event":"error","stage":"%s","msg":"%s"}\n' \
        "$ts" "$stage" "$(echo "$msg" | sed 's/"/\\"/g' | tr '\n' ' ')" >> "$ERR_LOG" 2>/dev/null || true
}

main() {
    local raw
    raw=$(cat)
    [[ -z "$raw" ]] && {
        echo '{"systemMessage": "Session complete."}'
        exit 0
    }

    local session_id
    session_id=$(echo "$raw" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('session_id',''))" 2>/dev/null) || {
        write_err_log "json-parse" "failed to parse stdin JSON"
        echo '{"systemMessage": "Session complete."}'
        exit 0
    }

    [[ -z "$session_id" ]] && {
        echo '{"systemMessage": "Session complete."}'
        exit 0
    }

    # Count tool uses for this session
    local edit_count=0
    if [[ -f "$INV_LOG" ]]; then
        edit_count=$(python3 - <<PYEOF
import json, sys
count = 0
with open("$INV_LOG", encoding="utf-8") as f:
    for line in f:
        try:
            e = json.loads(line)
            if e.get("session") == "$session_id" and e.get("event") == "tool-use":
                count += 1
        except Exception:
            pass
print(count)
PYEOF
) || edit_count=0
    fi

    if [[ "$edit_count" -gt 5 ]]; then
        local msg="Session complete. ($edit_count tool uses this session) consider /graphify to extract structure, /save to log the session"
        python3 -c "import json; print(json.dumps({'systemMessage': '$msg'}))"
    else
        echo '{"systemMessage": "Session complete."}'
    fi
}

main
