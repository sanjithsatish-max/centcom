#!/usr/bin/env bash
# UserPromptSubmit hook for auto-invoke (macOS/Linux)
#
# Reads the user's prompt from stdin JSON, runs classifier.py, and emits
# a hookSpecificOutput with additionalContext containing the cooperative
# directive that forces the matched skill/agent invocations.
#
# Fail-open: any error logs to log/errors.jsonl and passes the prompt through
# unmodified. Never blocks the user because of a hook bug.

set -uo pipefail

SKILL_ROOT="${HOME}/.claude/skills/auto-invoke"
LOG_DIR="${SKILL_ROOT}/log"
ERR_LOG="${LOG_DIR}/errors.jsonl"
CLASS_LOG="${LOG_DIR}/classifications.jsonl"

mkdir -p "$LOG_DIR"

write_err_log() {
    local stage="$1"
    local msg="$2"
    local ts
    ts=$(date -u +"%Y-%m-%dT%H:%M:%SZ" 2>/dev/null || echo "")
    local entry
    entry=$(printf '{"ts":"%s","event":"error","stage":"%s","msg":"%s"}' \
        "$ts" "$stage" "$(echo "$msg" | sed 's/"/\\"/g' | tr '\n' ' ')")
    echo "$entry" >> "$ERR_LOG" 2>/dev/null || true
}

main() {
    local raw
    raw=$(cat)
    [[ -z "$raw" ]] && exit 0

    local prompt session_id
    prompt=$(echo "$raw" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('prompt',''))" 2>/dev/null) || {
        write_err_log "json-parse" "failed to parse stdin JSON"
        exit 0
    }
    session_id=$(echo "$raw" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('session_id',''))" 2>/dev/null) || true

    [[ -z "$prompt" ]] && exit 0

    # Run the classifier
    local result
    result=$(python3 "${SKILL_ROOT}/classifier.py" --prompt "$prompt" 2>/dev/null) || {
        write_err_log "classifier-crash" "classifier.py exited non-zero"
        exit 0
    }
    [[ -z "$result" ]] && {
        write_err_log "classifier-empty" "classifier returned empty stdout"
        exit 0
    }

    # Log the classification
    local preview matched_rules forces
    preview=$(echo "$prompt" | cut -c1-120 | sed 's/"/\\"/g' | tr '\n' ' ')
    matched_rules=$(echo "$result" | python3 -c "import sys,json; d=json.load(sys.stdin); print(json.dumps(d.get('matched_rules',[])))" 2>/dev/null || echo "[]")
    forces=$(echo "$result" | python3 -c "import sys,json; d=json.load(sys.stdin); print(json.dumps(d.get('forces',[])))" 2>/dev/null || echo "[]")
    local ts
    ts=$(date -u +"%Y-%m-%dT%H:%M:%SZ" 2>/dev/null || echo "")
    printf '{"ts":"%s","session":"%s","prompt_preview":"%s","matched_rules":%s,"forces":%s}\n' \
        "$ts" "$session_id" "$preview" "$matched_rules" "$forces" >> "$CLASS_LOG" 2>/dev/null || true

    # Extract directive
    local directive
    directive=$(echo "$result" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('directive',''))" 2>/dev/null) || {
        write_err_log "directive-extract" "failed to extract directive"
        exit 0
    }

    [[ -z "$directive" ]] && exit 0

    # Emit the cooperative directive as additionalContext
    python3 - <<PYEOF
import json, sys
directive = """$directive"""
out = {
    "hookSpecificOutput": {
        "hookEventName": "UserPromptSubmit",
        "additionalContext": directive,
    }
}
print(json.dumps(out))
PYEOF
}

main
