"""add_rule.py — append a new rule to patterns.yaml and add a test case.

Usage:
    python add_rule.py --skill <name> --triggers "<comma-separated phrases>" \\
                       --tier <tier-id> [--reason "<why>"] [--patterns <path>]

Example:
    python add_rule.py \\
        --skill my-deploy-skill \\
        --triggers "deploy,ship,release,push to prod,go live" \\
        --tier execution-code \\
        --reason "Deployment prompts should gate on coder + critical-thinking"

What it does:
    1. Builds a regex from the trigger phrases (word boundaries, escaped).
    2. Appends a valid YAML rule entry to patterns.yaml.
    3. Appends a pytest test case to tests/test_classifier.py.
    4. Runs pytest to confirm no regression.

No LLM calls. Stdlib + PyYAML only.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import textwrap
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    print("add_rule: PyYAML not installed. Run: pip install pyyaml", file=sys.stderr)
    sys.exit(1)

SKILL_DIR = Path(__file__).parent.parent
DEFAULT_PATTERNS = SKILL_DIR / "patterns.yaml"
DEFAULT_TESTS = SKILL_DIR / "tests" / "test_classifier.py"

VALID_TIERS = {
    "external-content", "council-trigger", "scout-validate",
    "planning", "orchestration", "execution-code", "review", "research",
}

# Default skills per tier (what gets added to force[] when none specified)
TIER_DEFAULT_FORCES: dict[str, list[str]] = {
    "external-content":  ["web-safety"],
    "council-trigger":   ["anthropic-skills:llm-council", "critical-thinking"],
    "scout-validate":    [],
    "planning":          ["critical-thinking"],
    "orchestration":     ["agent-orchestrator-task"],
    "execution-code":    ["agent-coder", "critical-thinking"],
    "review":            ["adversarial-review", "agent-reviewer"],
    "research":          ["agent-researcher", "web-safety"],
}

TIER_PRIORITIES: dict[str, int] = {
    "external-content": 10,
    "council-trigger":  12,
    "scout-validate":   11,
    "planning":          8,
    "orchestration":     9,
    "execution-code":    7,
    "review":            7,
    "research":          6,
}

TIER_SUBAGENT_MODELS: dict[str, str | None] = {
    "external-content": None,
    "council-trigger":  "opus",
    "scout-validate":   "haiku",
    "planning":         "sonnet",
    "orchestration":    "sonnet",
    "execution-code":   "sonnet",
    "review":           "sonnet",
    "research":         "haiku",
}


def _build_regex(triggers: list[str]) -> str:
    """Build a case-insensitive regex from trigger phrases using word boundaries."""
    escaped = [re.escape(t.strip()) for t in triggers if t.strip()]
    if not escaped:
        raise ValueError("No trigger phrases provided")
    # Multi-word phrases: keep as-is (re.escape handles spaces).
    # Single words: wrap in \b.
    parts = []
    for phrase in escaped:
        if " " in phrase:
            parts.append(phrase)
        else:
            parts.append(r"\b" + phrase + r"\b")
    inner = "|".join(f"({p})" for p in parts)
    return f"(?i)({inner})"


def _load_patterns_text(path: Path) -> str:
    if not path.exists():
        raise FileNotFoundError(f"patterns.yaml not found at {path}")
    return path.read_text(encoding="utf-8")


def _append_rule(
    path: Path,
    rule_id: str,
    pattern: str,
    tier: str,
    skill_name: str,
    reason: str,
    force_override: list[str] | None = None,
) -> None:
    """Append a YAML rule block to patterns.yaml."""
    forces = force_override if force_override is not None else TIER_DEFAULT_FORCES.get(tier, [])
    priority = TIER_PRIORITIES.get(tier, 5)
    subagent = TIER_SUBAGENT_MODELS.get(tier)

    # Build the YAML block as a string (avoid yaml.dump to preserve comments)
    lines = [
        "",
        f"  # ─── user-added: {skill_name} ({'─' * (50 - len(skill_name) - 14)})",
        f"  - id: {rule_id}",
        f"    pattern: {json_ish_str(pattern)}",
        f"    force: [{', '.join(forces)}]",
        f"    priority: {priority}",
    ]
    if subagent:
        lines.append(f"    subagent_model: {subagent}")
    if reason:
        lines.append(f"    reason: {json_ish_str(reason)}")

    existing = path.read_text(encoding="utf-8")
    path.write_text(existing.rstrip() + "\n" + "\n".join(lines) + "\n", encoding="utf-8")


def json_ish_str(s: str) -> str:
    """Quote a string for YAML values (double-quoted, escape backslashes)."""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _append_test(tests_path: Path, rule_id: str, sample_prompt: str, skill_name: str) -> None:
    """Append a minimal pytest test case to test_classifier.py."""
    fn_name = "test_" + re.sub(r"[^a-z0-9]", "_", rule_id.lower()).strip("_")
    test_code = textwrap.dedent(f"""

        def {fn_name}(rules):
            \"\"\"Auto-generated test for user-added rule: {rule_id} (skill: {skill_name})\"\"\"
            result = classify({sample_prompt!r}, rules)
            assert {rule_id!r} in result["matched_rules"], (
                f"Expected rule {rule_id!r} to match prompt {sample_prompt!r}, "
                f"got {{result['matched_rules']}}"
            )
    """)
    existing = tests_path.read_text(encoding="utf-8")
    tests_path.write_text(existing.rstrip() + "\n" + test_code, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    import json as _json

    parser = argparse.ArgumentParser(description="Add a rule to patterns.yaml")
    parser.add_argument("--skill", required=True, help="Skill name (e.g. my-deploy-skill)")
    parser.add_argument("--triggers", required=True,
                        help="Comma-separated trigger phrases (e.g. 'deploy,ship,release')")
    parser.add_argument("--tier", required=True, choices=sorted(VALID_TIERS),
                        help="Which tier class this rule belongs to")
    parser.add_argument("--reason", default="", help="Human-readable reason for this rule")
    parser.add_argument("--patterns", default=str(DEFAULT_PATTERNS),
                        help=f"Path to patterns.yaml (default: {DEFAULT_PATTERNS})")
    parser.add_argument("--tests", default=str(DEFAULT_TESTS),
                        help=f"Path to test_classifier.py (default: {DEFAULT_TESTS})")
    parser.add_argument("--no-pytest", action="store_true",
                        help="Skip running pytest after appending the rule")
    args = parser.parse_args(argv)

    patterns_path = Path(args.patterns)
    tests_path = Path(args.tests)

    triggers = [t.strip() for t in args.triggers.split(",") if t.strip()]
    if not triggers:
        print("add_rule: no trigger phrases provided", file=sys.stderr)
        return 1

    try:
        pattern = _build_regex(triggers)
    except ValueError as e:
        print(f"add_rule: {e}", file=sys.stderr)
        return 1

    rule_id = re.sub(r"[^a-z0-9-]", "-", args.skill.lower()).strip("-")

    try:
        _append_rule(
            path=patterns_path,
            rule_id=rule_id,
            pattern=pattern,
            tier=args.tier,
            skill_name=args.skill,
            reason=args.reason,
        )
    except FileNotFoundError as e:
        print(f"add_rule: {e}", file=sys.stderr)
        return 1

    print(f"add_rule: appended rule '{rule_id}' to {patterns_path}", file=sys.stderr)

    # Append a test case using the first trigger phrase as the sample prompt
    sample = f"{triggers[0]} something"
    if tests_path.exists():
        _append_test(tests_path, rule_id, sample, args.skill)
        print(f"add_rule: appended test '{rule_id}' to {tests_path}", file=sys.stderr)
    else:
        print(f"add_rule: tests file not found at {tests_path}, skipping test append",
              file=sys.stderr)

    if not args.no_pytest:
        print("add_rule: running pytest to verify no regression...", file=sys.stderr)
        result = subprocess.run(
            [sys.executable, "-m", "pytest", str(tests_path), "-v", "--tb=short"],
            cwd=str(SKILL_DIR),
        )
        return result.returncode

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
