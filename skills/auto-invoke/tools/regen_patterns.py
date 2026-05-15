"""regen_patterns.py — regenerate patterns.yaml against current skill catalog.

Diffs the live ~/.claude/skills/ catalog against the install-time snapshot,
proposes rule additions for new skills and removals for skills that are gone,
and updates patterns.yaml interactively. Re-writes the snapshot when done.

Usage:
    python regen_patterns.py                          # interactive (default)
    python regen_patterns.py --non-interactive --yes  # accept all proposed changes
    python regen_patterns.py --dry-run                # print diff only, don't write
    python regen_patterns.py --skills-dir <path>      # override scan root
    python regen_patterns.py --patterns <path>        # override patterns.yaml path

No LLM calls. Stdlib + PyYAML only.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    print("regen_patterns: PyYAML not installed. Run: pip install pyyaml", file=sys.stderr)
    sys.exit(1)

# Reuse the shared infrastructure from sibling tools.
_TOOLS_DIR = Path(__file__).parent
sys.path.insert(0, str(_TOOLS_DIR))
from discover_skills import discover, _expand_home  # noqa: E402
from add_rule import (                              # noqa: E402
    TIER_DEFAULT_FORCES,
    TIER_PRIORITIES,
    TIER_SUBAGENT_MODELS,
    VALID_TIERS,
)

SKILL_DIR = _TOOLS_DIR.parent
DEFAULT_PATTERNS = SKILL_DIR / "patterns.yaml"
DEFAULT_SNAPSHOT = SKILL_DIR / ".installed-skills.snapshot.json"


def _load_snapshot(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"skills": []}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"regen_patterns: snapshot at {path} is corrupt: {e}", file=sys.stderr)
        return {"skills": []}


def _write_snapshot(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _load_patterns(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"rules": []}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {"rules": []}


def _build_regex(triggers: list[str]) -> str:
    """Word-boundary regex over the triggers, case-insensitive at the start."""
    escaped = [re.escape(t.strip().lower()) for t in triggers if t.strip()]
    if not escaped:
        return ""
    return r"(?i)\b(" + "|".join(escaped) + r")\b"


def _propose_rule(skill: dict[str, Any]) -> dict[str, Any]:
    """Build a draft rule dict from a discovered-skill entry."""
    name = skill["name"]
    tier = skill.get("suggested_tier", "execution-code")
    if tier not in VALID_TIERS:
        tier = "execution-code"

    triggers = skill.get("trigger_words", [])
    pattern = _build_regex(triggers) if triggers else r"(?i)\b" + re.escape(name) + r"\b"

    # Force list: tier default + the skill itself (deduped, skipping when tier is scout)
    force = list(TIER_DEFAULT_FORCES.get(tier, []))
    if tier != "scout-validate" and name not in force:
        force.append(name)

    return {
        "id": f"auto-{name.replace(':', '-').replace('_', '-')}",
        "pattern": pattern,
        "force": force,
        "priority": TIER_PRIORITIES.get(tier, 5),
        "subagent_model": TIER_SUBAGENT_MODELS.get(tier),
        "always": skill.get("always", False),
        "reason": f"Auto-generated for skill '{name}' (tier: {tier})",
    }


def _diff_catalogs(
    current: list[dict[str, Any]],
    snapshot: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[tuple[dict[str, Any], dict[str, Any]]]]:
    """Return (new_skills, removed_skills, tier_changes)."""
    current_by_name = {s["name"]: s for s in current}
    snapshot_by_name = {s["name"]: s for s in snapshot}

    new_names = set(current_by_name) - set(snapshot_by_name)
    removed_names = set(snapshot_by_name) - set(current_by_name)
    common_names = set(current_by_name) & set(snapshot_by_name)

    new_skills = [current_by_name[n] for n in sorted(new_names)]
    removed_skills = [snapshot_by_name[n] for n in sorted(removed_names)]

    tier_changes: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for n in sorted(common_names):
        before = snapshot_by_name[n].get("suggested_tier")
        after = current_by_name[n].get("suggested_tier")
        if before and after and before != after:
            tier_changes.append((snapshot_by_name[n], current_by_name[n]))

    return new_skills, removed_skills, tier_changes


def _prompt_yes_no(question: str, default_no: bool = True) -> bool:
    suffix = " [y/N]: " if default_no else " [Y/n]: "
    resp = input(question + suffix).strip().lower()
    if not resp:
        return not default_no
    return resp in ("y", "yes")


def _format_rule_preview(rule: dict[str, Any]) -> str:
    return (
        f"  id:             {rule['id']}\n"
        f"  pattern:        {rule['pattern']}\n"
        f"  force:          {rule['force']}\n"
        f"  priority:       {rule['priority']}\n"
        f"  subagent_model: {rule.get('subagent_model')}\n"
        f"  reason:         {rule['reason']}"
    )


def regen(
    skills_dir: Path,
    patterns_path: Path,
    snapshot_path: Path,
    non_interactive: bool = False,
    yes_to_all: bool = False,
    dry_run: bool = False,
) -> int:
    discovery = discover(skills_dir)
    current = discovery["skills"]
    snapshot = _load_snapshot(snapshot_path).get("skills", [])

    new_skills, removed_skills, tier_changes = _diff_catalogs(current, snapshot)

    print(
        f"Discovered {len(current)} skills "
        f"({len(current) - len(new_skills)} unchanged, "
        f"{len(new_skills)} new, "
        f"{len(removed_skills)} removed, "
        f"{len(tier_changes)} tier changes)."
    )

    if not (new_skills or removed_skills or tier_changes):
        print("regen_patterns: nothing to do.")
        if dry_run:
            return 0
        # Still refresh the snapshot in case description-only changes happened
        _write_snapshot(snapshot_path, {"skills": current})
        return 0

    patterns = _load_patterns(patterns_path)
    rules = patterns.get("rules", [])
    existing_ids = {r.get("id") for r in rules}

    changed = False

    # ─── New skills: propose rule additions
    for skill in new_skills:
        draft = _propose_rule(skill)
        if draft["id"] in existing_ids:
            print(f"  SKIP new skill '{skill['name']}' — rule id '{draft['id']}' already exists in patterns.yaml.")
            continue
        print(f"\nNEW SKILL: {skill['name']}")
        print(_format_rule_preview(draft))
        if non_interactive:
            accept = yes_to_all
        else:
            accept = _prompt_yes_no("  Add this rule to patterns.yaml?", default_no=False)
        if accept and not dry_run:
            rules.append(draft)
            existing_ids.add(draft["id"])
            changed = True
            print("  + added.")
        elif accept and dry_run:
            print("  + would add (dry-run).")
        else:
            print("  - skipped.")

    # ─── Removed skills: propose rule removals
    for skill in removed_skills:
        rule_id = f"auto-{skill['name'].replace(':', '-').replace('_', '-')}"
        if rule_id not in existing_ids:
            continue
        print(f"\nREMOVED SKILL: {skill['name']} (rule id: {rule_id})")
        if non_interactive:
            accept = yes_to_all
        else:
            accept = _prompt_yes_no("  Remove this rule from patterns.yaml?", default_no=False)
        if accept and not dry_run:
            rules = [r for r in rules if r.get("id") != rule_id]
            existing_ids.discard(rule_id)
            changed = True
            print("  - removed.")
        elif accept and dry_run:
            print("  - would remove (dry-run).")
        else:
            print("  ~ kept (orphaned rule; may misfire).")

    # ─── Tier changes: report only (user edits manually)
    for before, after in tier_changes:
        print(
            f"\nTIER CHANGE: {after['name']}  "
            f"{before.get('suggested_tier')} -> {after.get('suggested_tier')}"
        )
        print("  (tier changes are not auto-applied; edit patterns.yaml manually if desired)")

    if dry_run:
        print("\nDry run complete. No files written.")
        return 0

    if changed:
        patterns["rules"] = rules
        patterns_path.write_text(
            yaml.safe_dump(patterns, sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )
        print(f"\nUpdated {patterns_path}")

    _write_snapshot(snapshot_path, {"skills": current})
    print(f"Snapshot refreshed: {snapshot_path}")

    # Run pytest to confirm no regression
    test_dir = SKILL_DIR / "tests"
    if test_dir.exists():
        print("\nRunning pytest...")
        result = subprocess.run(
            [sys.executable, "-m", "pytest", str(test_dir), "-q"],
            capture_output=True, text=True,
        )
        print(result.stdout)
        if result.returncode != 0:
            print(result.stderr, file=sys.stderr)
            print("regen_patterns: pytest FAILED. Review changes manually.", file=sys.stderr)
            return result.returncode

    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Regenerate patterns.yaml against current skill catalog")
    parser.add_argument("--skills-dir", default="~/.claude/skills",
                        help="Root to scan (default: ~/.claude/skills)")
    parser.add_argument("--patterns", default=str(DEFAULT_PATTERNS),
                        help="patterns.yaml path (default: skill-local)")
    parser.add_argument("--snapshot", default=str(DEFAULT_SNAPSHOT),
                        help=".installed-skills.snapshot.json path")
    parser.add_argument("--non-interactive", action="store_true",
                        help="Skip prompts; combine with --yes to auto-accept")
    parser.add_argument("--yes", action="store_true",
                        help="Accept all proposed changes (with --non-interactive)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print diff only; do not write")
    args = parser.parse_args(argv)

    return regen(
        skills_dir=_expand_home(args.skills_dir),
        patterns_path=_expand_home(args.patterns),
        snapshot_path=_expand_home(args.snapshot),
        non_interactive=args.non_interactive,
        yes_to_all=args.yes,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
