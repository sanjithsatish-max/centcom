"""Tests for regen_patterns.py — verifying the diff logic and patterns.yaml updates."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

SKILL_DIR = Path(__file__).parent.parent
TOOLS_DIR = SKILL_DIR / "tools"
sys.path.insert(0, str(TOOLS_DIR))

import regen_patterns  # noqa: E402


@pytest.fixture
def fake_skills_dir(tmp_path: Path) -> Path:
    """Build a fake ~/.claude/skills/ tree with three skills + auto-invoke sibling."""
    skills = tmp_path / "skills"
    skills.mkdir()
    for name, description in [
        ("agent-coder", "Agent skill for coder - invoke with $agent-coder. Use when the user mentions implement, build, fix."),
        ("agent-reviewer", "Agent skill for reviewer - invoke with $agent-reviewer. Use when reviewing PRs."),
        ("graphify", "Transform any corpus into a navigable knowledge graph. Trigger with /graphify."),
    ]:
        d = skills / name
        d.mkdir()
        (d / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: {description}\n---\n\n# {name}\n",
            encoding="utf-8",
        )
    # Sibling auto-invoke dir for snapshot writes
    (skills / "auto-invoke").mkdir()
    return skills


@pytest.fixture
def empty_patterns(tmp_path: Path) -> Path:
    p = tmp_path / "patterns.yaml"
    p.write_text("rules: []\n", encoding="utf-8")
    return p


@pytest.fixture
def empty_snapshot(tmp_path: Path) -> Path:
    s = tmp_path / "snapshot.json"
    s.write_text('{"skills": []}', encoding="utf-8")
    return s


def test_diff_all_new(fake_skills_dir, empty_patterns, empty_snapshot):
    """All discovered skills are new when the snapshot is empty."""
    rc = regen_patterns.regen(
        skills_dir=fake_skills_dir,
        patterns_path=empty_patterns,
        snapshot_path=empty_snapshot,
        non_interactive=True,
        yes_to_all=True,
        dry_run=False,
    )
    assert rc == 0
    patterns = yaml.safe_load(empty_patterns.read_text(encoding="utf-8"))
    rule_ids = {r["id"] for r in patterns["rules"]}
    assert "auto-agent-coder" in rule_ids
    assert "auto-agent-reviewer" in rule_ids
    assert "auto-graphify" in rule_ids


def test_dry_run_does_not_write(fake_skills_dir, empty_patterns, empty_snapshot):
    original_patterns = empty_patterns.read_text(encoding="utf-8")
    rc = regen_patterns.regen(
        skills_dir=fake_skills_dir,
        patterns_path=empty_patterns,
        snapshot_path=empty_snapshot,
        non_interactive=True,
        yes_to_all=True,
        dry_run=True,
    )
    assert rc == 0
    assert empty_patterns.read_text(encoding="utf-8") == original_patterns


def test_removed_skill_removes_rule(fake_skills_dir, empty_patterns, empty_snapshot, tmp_path):
    # Initial run populates patterns and snapshot
    regen_patterns.regen(
        skills_dir=fake_skills_dir,
        patterns_path=empty_patterns,
        snapshot_path=empty_snapshot,
        non_interactive=True,
        yes_to_all=True,
        dry_run=False,
    )
    # Now remove graphify skill
    (fake_skills_dir / "graphify" / "SKILL.md").unlink()
    (fake_skills_dir / "graphify").rmdir()

    # Second run should remove the rule
    regen_patterns.regen(
        skills_dir=fake_skills_dir,
        patterns_path=empty_patterns,
        snapshot_path=empty_snapshot,
        non_interactive=True,
        yes_to_all=True,
        dry_run=False,
    )
    patterns = yaml.safe_load(empty_patterns.read_text(encoding="utf-8"))
    rule_ids = {r["id"] for r in patterns["rules"]}
    assert "auto-graphify" not in rule_ids
    assert "auto-agent-coder" in rule_ids  # untouched


def test_idempotent_when_no_changes(fake_skills_dir, empty_patterns, empty_snapshot):
    # Run once
    regen_patterns.regen(
        skills_dir=fake_skills_dir,
        patterns_path=empty_patterns,
        snapshot_path=empty_snapshot,
        non_interactive=True,
        yes_to_all=True,
        dry_run=False,
    )
    first_patterns = empty_patterns.read_text(encoding="utf-8")

    # Run again — nothing should change
    regen_patterns.regen(
        skills_dir=fake_skills_dir,
        patterns_path=empty_patterns,
        snapshot_path=empty_snapshot,
        non_interactive=True,
        yes_to_all=True,
        dry_run=False,
    )
    assert empty_patterns.read_text(encoding="utf-8") == first_patterns


def test_proposed_rule_has_required_fields(fake_skills_dir):
    """Each proposed rule includes id, pattern, force, priority, reason."""
    from discover_skills import discover  # noqa: E402
    result = discover(fake_skills_dir)
    assert len(result["skills"]) == 3
    for skill in result["skills"]:
        rule = regen_patterns._propose_rule(skill)
        assert "id" in rule
        assert "pattern" in rule
        assert "force" in rule
        assert "priority" in rule
        assert "reason" in rule
        assert rule["pattern"].startswith("(?i)")
