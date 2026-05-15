#!/usr/bin/env bash
# PreToolUse hook for auto-invoke (macOS/Linux)
#
# Currently WARN-ONLY: logs a note to invocations.jsonl when a destructive
# tool fires. Does NOT block. Promote to blocking once the catalog stabilizes.
#
# Fail-open on any error — never blocks the user because of hook bugs.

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
    [[ -z "$raw" ]] && exit 0

    local tool_name session_id
    tool_name=$(echo "$raw" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('tool_name',''))" 2>/dev/null) || {
        write_err_log "json-parse" "failed to parse stdin JSON"
        exit 0
    }
    session_id=$(echo "$raw" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('session_id',''))" 2>/dev/null) || true

    [[ -z "$tool_name" ]] && exit 0

    # Only watch destructive tools
    case "$tool_name" in
        Edit|Write|Bash|PowerShell|NotebookEdit) ;;
        *) exit 0 ;;
    esac

    # Log every destructive tool use
    local ts
    ts=$(date -u +"%Y-%m-%dT%H:%M:%SZ" 2>/dev/null || echo "")
    printf '{"ts":"%s","session":"%s","event":"tool-use","tool":"%s"}\n' \
        "$ts" "$session_id" "$tool_name" >> "$INV_LOG" 2>/dev/null || true

    # Warn-only mode: no decision/block emitted.
    exit 0
}

main
