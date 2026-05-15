"""Regex prompt classifier for auto-invoke.

Reads patterns.yaml, scans the user prompt, returns the union of forced
invocations from all matching rules, ordered by priority (highest first).

No LLM calls. Stdlib + PyYAML only. Fail-open on any error — print empty
result and emit a structured error to stderr; never crash the hook.

CLI:
    python -m classifier --prompt "<text>"
    python classifier.py --prompt "<text>"

Output (stdout, JSON):
    {"forces": ["skill-id", ...],
     "matched_rules": ["rule-id", ...],
     "directive": "<cooperative directive to inject>"}
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

PATTERNS_PATH = Path(__file__).parent / "patterns.yaml"


def load_rules(path: Path = PATTERNS_PATH) -> list[dict[str, Any]]:
    """Load and validate rules from patterns.yaml. Returns [] on any error."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        rules = data.get("rules", [])
        valid: list[dict[str, Any]] = []
        for r in rules:
            if not isinstance(r, dict):
                continue
            if not all(k in r for k in ("id", "pattern", "force")):
                continue
            r.setdefault("priority", 5)
            r.setdefault("reason", "")
            valid.append(r)
        return valid
    except Exception as e:  # noqa: BLE001 — fail-open by design
        print(f"classifier: rule load failed: {e}", file=sys.stderr)
        return []


def classify(prompt: str, rules: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Match prompt against rules. Returns the classification dict."""
    if rules is None:
        rules = load_rules()
    matched: list[dict[str, Any]] = []
    for r in rules:
        try:
            if re.search(r["pattern"], prompt):
                matched.append(r)
        except re.error as e:
            print(f"classifier: bad regex in rule {r.get('id')}: {e}", file=sys.stderr)
            continue

    matched.sort(key=lambda r: r.get("priority", 5), reverse=True)

    # Discretion: if any matched rule sets `exclusive: true`, drop all
    # lower-priority *non-`always`* rules. `always: true` rules (security
    # controls like web-safety) can never be suppressed.
    if matched:
        exclusive_priorities = [r.get("priority", 5) for r in matched if r.get("exclusive")]
        if exclusive_priorities:
            cutoff = max(exclusive_priorities)
            matched = [
                r for r in matched
                if r.get("priority", 5) >= cutoff or r.get("always")
            ]

    # Union the force lists, preserving first-seen order (highest-priority wins ordering).
    forces: list[str] = []
    seen: set[str] = set()
    for r in matched:
        for skill in r.get("force", []):
            if skill not in seen:
                seen.add(skill)
                forces.append(skill)

    matched_rule_ids = [r["id"] for r in matched]

    # Recommended sub-agent model: take from the highest-priority matched rule
    # that specifies a `subagent_model`. Tier 0 (no matches) -> None.
    subagent_model: str | None = None
    for r in matched:  # already sorted by priority desc
        if r.get("subagent_model"):
            subagent_model = r["subagent_model"]
            break

    directive = _build_directive(matched, forces, subagent_model)

    return {
        "forces": forces,
        "matched_rules": matched_rule_ids,
        "subagent_model": subagent_model,
        "directive": directive,
    }


def _build_directive(matched: list[dict[str, Any]], forces: list[str],
                     subagent_model: str | None = None) -> str:
    """Compose the cooperative directive that gets injected into the prompt's context.

    The shape is deliberately *cooperative*, not adversarial. Per the BANANA test
    (2026-05-13): directives that frame themselves as serving the user's request
    compose with Claude's reasoning; directives that frame themselves as overriding
    the user trigger prompt-injection defenses and get rejected.
    """
    if not forces and not subagent_model:
        return ""
    matched_ids = {r["id"] for r in matched}
    parts: list[str] = []
    if forces:
        reasons = "; ".join(r.get("reason", "") for r in matched if r.get("reason"))
        skill_list = ", ".join(forces)
        parts.append(
            f"AUTO-INVOKE: In service of the user's request, invoke the following "
            f"skills/agents before responding: {skill_list}. Rationale: {reasons}."
        )
    # Scout-validate is special: emit explicit pathfinder framing instead of a generic
    # subagent-model line. This is a verification prompt — route to Haiku to probe via
    # tool calls (Read/Bash/WebFetch), not to reason heavily.
    if "scout-validate" in matched_ids:
        parts.append(
            "PATHFINDER MODE: This prompt is asking to verify external state (existence, "
            "availability, behavior, dependency status). Do NOT engage Sonnet/Opus reasoning "
            "to speculate -- spawn a Haiku Agent (model=\"haiku\") that probes the actual "
            "state via tool calls (Read, Bash, WebFetch as appropriate), then report a "
            "single sentence: YES/NO + one-line evidence. Skip the Haiku scout only if the "
            "answer is already in conversation context."
        )
    elif subagent_model:
        parts.append(
            f"SUBAGENT MODEL: when spawning any Agent tool calls for this turn, "
            f"pass model=\"{subagent_model}\" -- this is the cost-appropriate tier "
            f"for the matched prompt class. (Per the model-routing convention: "
            f"opus = planning/strategy, sonnet = code/standard, haiku = research/trivial.)"
        )
    # Scout-first nudge for execution-code and planning (not council — council is its
    # own deliberate process). If the prompt makes external-state assumptions (file
    # exists, API responds, library shape), validate cheaply before committing
    # heavyweight reasoning. Military analogy: scouts before tanks.
    if matched_ids & {"execution-code", "planning"}:
        parts.append(
            "PATHFINDER FIRST: Before milestone tool calls that depend on external-state "
            "assumptions (file/dir existence, API behavior, library availability, command "
            "flags, dependency freshness), spawn a Haiku Agent (model=\"haiku\") to verify "
            "FIRST. Only commit to Sonnet/Opus reasoning after a green scout report. Skip "
            "scouting when retry cost is bounded (one tool call away) or when doing IS testing."
        )
    parts.append(
        "Surface a one-line verdict at the top of your response prefixed with 'AUDIT:'. "
        "If a forced skill is genuinely not applicable (e.g. critical-thinking on a "
        "trivial factual lookup), say so in the AUDIT line and skip it -- do not perform "
        "theater. Source: ~/.claude/skills/auto-invoke/patterns.yaml"
    )
    return " ".join(parts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="auto-invoke regex prompt classifier")
    parser.add_argument("--prompt", required=True, help="The user prompt to classify")
    parser.add_argument("--patterns", default=str(PATTERNS_PATH),
                        help="Path to patterns.yaml (default: skill-local)")
    args = parser.parse_args(argv)

    rules = load_rules(Path(args.patterns))
    result = classify(args.prompt, rules)
    json.dump(result, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
