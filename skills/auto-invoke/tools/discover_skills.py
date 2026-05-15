"""discover_skills.py — scan ~/.claude/skills/ for installed SKILL.md files.

Parses YAML frontmatter from each SKILL.md, extracts name, description, and
trigger words, and suggests a tier assignment for each skill.

Usage:
    python discover_skills.py
    python discover_skills.py --skills-dir /custom/path/to/skills

Output (stdout, JSON):
    {
      "skills": [
        {
          "name": "agent-coder",
          "path": "~/.claude/skills/agent-coder/SKILL.md",
          "description": "Agent skill for coder - invoke with $agent-coder",
          "trigger_words": ["coder", "code", "implement"],
          "suggested_tier": "execution-code"
        },
        ...
      ],
      "snapshot_path": "~/.claude/skills/auto-invoke/.installed-skills.snapshot.json"
    }

No LLM calls. Stdlib + PyYAML only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    print(
        "discover_skills: PyYAML not installed. Run: pip install pyyaml",
        file=sys.stderr,
    )
    sys.exit(1)

# ─── Tier assignment heuristics ──────────────────────────────────────────────
# Map tier id -> list of keyword fragments. If a skill's description contains
# any of these fragments, it gets assigned to that tier. First match wins
# (checked in priority order).
TIER_KEYWORDS: list[tuple[str, list[str]]] = [
    ("external-content",  ["fetch", "scrape", "web content", "external content", "url", "prompt injection"]),
    ("council-trigger",   ["council", "llm-council", "multi-model", "architecture decision", "strategic"]),
    ("scout-validate",    ["verify", "existence", "availability probe", "check if", "pathfinder"]),
    ("orchestration",     ["orchestrat", "multi-step", "coordinate", "parallel", "swarm"]),
    ("review",            ["review", "adversarial", "audit", "critique", "red-team", "reviewer"]),
    ("research",          ["research", "investigate", "look up", "gather sources", "survey"]),
    ("planning",          ["plan", "design", "strategy", "roadmap", "approach"]),
    ("execution-code",    ["coder", "implement", "build", "fix", "refactor", "code"]),
]

# Known security-always skills
ALWAYS_SKILLS = {"web-safety"}


def _expand_home(path_str: str) -> Path:
    return Path(path_str).expanduser()


def _parse_frontmatter(text: str) -> dict[str, Any]:
    """Extract YAML frontmatter between leading --- delimiters. Returns {} if absent."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    end = None
    for i, line in enumerate(lines[1:], 1):
        if line.strip() == "---":
            end = i
            break
    if end is None:
        return {}
    fm_text = "\n".join(lines[1:end])
    try:
        data = yaml.safe_load(fm_text) or {}
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _extract_trigger_words(description: str) -> list[str]:
    """
    Parse trigger words from skill descriptions.

    Skill descriptions commonly front-load trigger phrases using patterns like:
      "Use when the user mentions X, Y, Z"
      "invoke with $agent-<name>"
      "Trigger with /command"
      "Use for X, Y — also handles Z"
    Extract the nouns/verbs that would appear in a user prompt.
    """
    triggers: list[str] = []

    # 1. Phrases after "Use when" or "use for" up to first period/semicolon/dash
    use_when = re.findall(
        r"(?:use when|use for|trigger when|fires when)\s+([^.;—\n]{3,80})",
        description, re.IGNORECASE
    )
    for phrase in use_when:
        # Split on commas, 'and', 'or'
        words = re.split(r"[,/]|\s+and\s+|\s+or\s+", phrase)
        for w in words:
            w = w.strip().strip('"').strip("'").lower()
            if 3 <= len(w) <= 40:
                triggers.append(w)

    # 2. Agent handle: "$agent-<name>" -> split on hyphens
    handles = re.findall(r"\$agent-([a-z0-9-]+)", description, re.IGNORECASE)
    for h in handles:
        parts = h.split("-")
        triggers.extend(parts)

    # 3. Command tokens: "/command" -> the command name
    commands = re.findall(r"/([a-z][a-z0-9-]+)", description, re.IGNORECASE)
    triggers.extend(commands)

    # 4. The skill name itself (split on hyphens, drop "agent" prefix)
    # Caller adds this separately if needed.

    # Deduplicate, filter stop words
    stop_words = {"the", "a", "an", "and", "or", "in", "on", "at", "to", "of",
                  "for", "is", "are", "was", "were", "be", "it", "this", "that",
                  "with", "from", "by", "as", "use", "when", "also", "invoke"}
    seen: set[str] = set()
    result: list[str] = []
    for t in triggers:
        t = t.strip()
        if t and t not in stop_words and t not in seen and len(t) >= 3:
            seen.add(t)
            result.append(t)

    return result


def _suggest_tier(name: str, description: str) -> str:
    """Assign a tier based on name + description heuristics."""
    combined = f"{name} {description}".lower()
    for tier, keywords in TIER_KEYWORDS:
        for kw in keywords:
            if kw in combined:
                return tier
    # Default: execution-code (catch-all)
    return "execution-code"


def discover(skills_dir: Path) -> dict[str, Any]:
    """Scan skills_dir for SKILL.md files and return the discovery result."""
    if not skills_dir.exists():
        return {"skills": [], "snapshot_path": str(skills_dir / "auto-invoke" / ".installed-skills.snapshot.json")}

    skills: list[dict[str, Any]] = []
    for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
        try:
            text = skill_md.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue

        fm = _parse_frontmatter(text)
        name = fm.get("name") or skill_md.parent.name
        description = fm.get("description") or ""
        if isinstance(description, dict):
            # Multi-line YAML string can parse as dict in edge cases; flatten
            description = " ".join(str(v) for v in description.values())

        trigger_words = _extract_trigger_words(str(description))
        # Also add name-derived tokens
        name_tokens = [t for t in name.replace("anthropic-skills:", "").split("-")
                       if len(t) >= 3 and t != "agent"]
        for t in name_tokens:
            if t not in trigger_words:
                trigger_words.append(t)

        tier = _suggest_tier(name, str(description))
        always = name in ALWAYS_SKILLS

        skills.append({
            "name": name,
            "path": str(skill_md).replace(str(Path.home()), "~"),
            "description": str(description)[:200],
            "trigger_words": trigger_words[:20],
            "suggested_tier": tier,
            "always": always,
        })

    snapshot_path = skills_dir / "auto-invoke" / ".installed-skills.snapshot.json"
    return {
        "skills": skills,
        "snapshot_path": str(snapshot_path).replace(str(Path.home()), "~"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Scan ~/.claude/skills/ for installed SKILL.md files"
    )
    parser.add_argument(
        "--skills-dir",
        default="~/.claude/skills",
        help="Root directory to scan (default: ~/.claude/skills)",
    )
    parser.add_argument(
        "--write-snapshot",
        action="store_true",
        help="Write .installed-skills.snapshot.json alongside patterns.yaml",
    )
    args = parser.parse_args(argv)

    skills_dir = _expand_home(args.skills_dir)
    result = discover(skills_dir)

    if args.write_snapshot and result["skills"]:
        snapshot_path = _expand_home(result["snapshot_path"])
        snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        snapshot_path.write_text(
            json.dumps(result, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"discover_skills: snapshot written to {snapshot_path}", file=sys.stderr)

    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
