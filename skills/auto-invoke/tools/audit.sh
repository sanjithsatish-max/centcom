#!/usr/bin/env bash
# audit.sh — query the auto-invoke logs (macOS/Linux)
#
# Usage:
#   audit.sh --last 10                       # last 10 classifications
#   audit.sh --prompt "plan something"       # trace what the classifier would decide
#   audit.sh --errors                        # last 20 errors
#   audit.sh --session <session_id>          # everything from one session

set -euo pipefail

SKILL_ROOT="${HOME}/.claude/skills/auto-invoke"
CLASS_LOG="${SKILL_ROOT}/log/classifications.jsonl"
INV_LOG="${SKILL_ROOT}/log/invocations.jsonl"
ERR_LOG="${SKILL_ROOT}/log/errors.jsonl"

LAST=0
PROMPT_ARG=""
ERRORS=false
SESSION=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --last)    LAST="${2:-10}"; shift 2 ;;
        --prompt)  PROMPT_ARG="${2}"; shift 2 ;;
        --errors)  ERRORS=true; shift ;;
        --session) SESSION="${2}"; shift 2 ;;
        *) echo "Unknown flag: $1" >&2; exit 1 ;;
    esac
done

show_last() {
    local path="$1"
    local n="$2"
    local label="$3"
    if [[ ! -f "$path" ]]; then
        echo "($label log empty)"
        return
    fi
    echo "=== $label (last $n) ==="
    tail -n "$n" "$path" | while IFS= read -r line; do
        if command -v jq &>/dev/null; then
            ts=$(echo "$line" | jq -r '.ts // "(no ts)"')
            if [[ "$label" == "classifications" ]]; then
                rules=$(echo "$line" | jq -r '(.matched_rules // []) | join(",")')
                forces=$(echo "$line" | jq -r '(.forces // []) | join(",")')
                preview=$(echo "$line" | jq -r '.prompt_preview // ""')
                echo "[$ts] rules=[$rules] forces=[$forces] prompt='$preview'"
            elif [[ "$label" == "invocations" ]]; then
                event=$(echo "$line" | jq -r '.event // ""')
                tool=$(echo "$line" | jq -r '.tool // ""')
                session=$(echo "$line" | jq -r '.session // ""')
                echo "[$ts] event=$event tool=$tool session=$session"
            elif [[ "$label" == "errors" ]]; then
                stage=$(echo "$line" | jq -r '.stage // ""')
                msg=$(echo "$line" | jq -r '.msg // ""')
                echo "[$ts] stage=$stage msg=$msg"
            fi
        else
            # Fallback: print raw line if jq not available
            echo "$line"
        fi
    done
}

if [[ -n "$PROMPT_ARG" ]]; then
    echo "=== classifier trace for: '$PROMPT_ARG' ==="
    python3 "${SKILL_ROOT}/classifier.py" --prompt "$PROMPT_ARG"
    exit 0
fi

if [[ "$ERRORS" == true ]]; then
    show_last "$ERR_LOG" 20 "errors"
    exit 0
fi

if [[ -n "$SESSION" ]]; then
    echo "=== session $SESSION ==="
    echo "--- classifications ---"
    if [[ -f "$CLASS_LOG" ]]; then
        if command -v jq &>/dev/null; then
            jq -c --arg s "$SESSION" 'select(.session == $s)' "$CLASS_LOG" || true
        else
            grep "\"$SESSION\"" "$CLASS_LOG" || true
        fi
    fi
    echo "--- invocations ---"
    if [[ -f "$INV_LOG" ]]; then
        if command -v jq &>/dev/null; then
            jq -c --arg s "$SESSION" 'select(.session == $s)' "$INV_LOG" || true
        else
            grep "\"$SESSION\"" "$INV_LOG" || true
        fi
    fi
    exit 0
fi

[[ "$LAST" -le 0 ]] && LAST=10
show_last "$CLASS_LOG" "$LAST" "classifications"
echo ""
show_last "$INV_LOG" "$LAST" "invocations"
