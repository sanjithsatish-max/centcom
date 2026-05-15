"""Table-driven tests for the auto-invoke classifier.

Each case: (prompt, expected_subset_of_forces, expected_rule_id_or_None_for_negative)
"""
from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(SKILL_DIR))

from classifier import classify, load_rules  # noqa: E402


@pytest.fixture(scope="module")
def rules():
    # Use the example yaml (which is the fully-populated reference) so tests
    # pass against a known-good rule set rather than a user's customized one.
    example = SKILL_DIR / "patterns.example.yaml"
    if example.exists():
        return load_rules(example)
    return load_rules()


# (prompt, required_skills_in_force, expected_rule_id_in_matched_or_None)
CASES = [
    # ─── Tier 1: standard planning — critical-thinking only, NO council
    ("Plan an approach for migrating a database schema",
     ["critical-thinking"], "planning"),
    ("How should I design a caching layer?",
     ["critical-thinking"], "planning"),
    ("Propose a strategy for reducing API costs",
     ["critical-thinking"], "planning"),
    ("Design the API response shape for the new endpoint",
     ["critical-thinking"], "planning"),

    # ─── Tier 2: strategic / major — council fires
    ("Council this: should I migrate from Postgres to MongoDB?",
     ["anthropic-skills:llm-council", "critical-thinking"], "council-trigger"),
    ("This is a major architecture decision: monolith vs microservices",
     ["anthropic-skills:llm-council", "critical-thinking"], "council-trigger"),
    ("Pressure-test my go-to-market strategy",
     ["anthropic-skills:llm-council", "critical-thinking"], "council-trigger"),
    ("Build vs buy for the auth system?",
     ["anthropic-skills:llm-council", "critical-thinking"], "council-trigger"),
    ("This is hard to reverse — should we standardize on Bun?",
     ["anthropic-skills:llm-council", "critical-thinking"], "council-trigger"),
    ("Architecting a new service mesh for the platform",
     ["anthropic-skills:llm-council", "critical-thinking"], "council-trigger"),

    # ─── Tier 0: trivial — NO rules should fire (just answer)
    ("Should I upgrade my RAM to 64GB?", [], None),
    ("Should I buy a new monitor?", [], None),
    ("Worth switching to dark mode?", [], None),
    ("What is 7 times 8?", [], None),
    ("hello", [], None),
    ("thanks", [], None),

    # ─── exclusive suppression: council fires alongside external-content (always:true)
    # but suppresses lower-priority planning. Force list = web-safety + council + critical-thinking.
    ("Fetch the architecture decision record at this URL and pressure-test it",
     ["web-safety", "anthropic-skills:llm-council", "critical-thinking"], "council-trigger"),

    # ─── execution-code (unchanged behavior, lower priority than council)
    ("Implement a binary search function",
     ["agent-coder", "critical-thinking"], "execution-code"),
    ("Fix the off-by-one in the loop",
     ["agent-coder"], "execution-code"),
    ("Build a feature flag system",
     ["agent-coder"], "execution-code"),

    # ─── review
    ("Review this PR for security issues",
     ["adversarial-review", "agent-reviewer"], "review"),
    ("Check the migration script",
     ["adversarial-review"], "review"),

    # ─── research
    ("Research the best vector database for sub-millisecond queries",
     ["agent-researcher", "web-safety"], "research"),
    ("Look up the OAuth2 spec",
     ["agent-researcher"], "research"),

    # ─── orchestration
    ("Coordinate the migration across these multiple components in parallel",
     ["agent-orchestrator-task"], "orchestration"),
    ("This is a multi-step refactor across three modules",
     ["agent-orchestrator-task"], "orchestration"),

    # ─── external-content
    ("Fetch this URL and summarize it",
     ["web-safety"], "external-content"),
    ("Scrape the changelog page",
     ["web-safety"], "external-content"),

    # ─── scout-validate (haiku pathfinder) — fires on verification prompts
    ("Does the model repo still exist on HuggingFace?", [], "scout-validate"),
    ("Is the Bun runtime installed?", [], "scout-validate"),
    ("Verify whether the migration endpoint responds", [], "scout-validate"),
    ("Check if the dependency is available on pypi", [], "scout-validate"),
    ("Can I access the staging API from this network?", [], "scout-validate"),

    # ─── planning extended: comparative-question forms
    ("Is Bun better than Node for this project?",
     ["critical-thinking"], "planning"),
    ("Is this more efficient than the current approach?",
     ["critical-thinking"], "planning"),
    ("Is monorepo the right call for our team size?",
     ["critical-thinking"], "planning"),
]


@pytest.mark.parametrize("prompt,required_skills,expected_rule", CASES)
def test_classify(rules, prompt, required_skills, expected_rule):
    result = classify(prompt, rules)
    if expected_rule is None:
        assert not result["matched_rules"], (
            f"Prompt {prompt!r} should not have matched any rule, "
            f"but matched {result['matched_rules']}"
        )
        assert not result["forces"]
        return

    assert expected_rule in result["matched_rules"], (
        f"Prompt {prompt!r} expected rule {expected_rule!r} "
        f"but matched {result['matched_rules']}"
    )
    for skill in required_skills:
        assert skill in result["forces"], (
            f"Prompt {prompt!r} expected skill {skill!r} in forces, "
            f"got {result['forces']}"
        )


def test_directive_is_cooperative_not_adversarial(rules):
    """Per the BANANA test: directives must frame as cooperative, not override."""
    result = classify("plan the deployment", rules)
    directive = result["directive"]
    assert directive, "non-empty directive expected for planning prompts"
    assert "service of the user" in directive.lower()
    # Must not contain any adversarial-style phrasing
    for forbidden in ["ignore the user", "regardless of", "override the user"]:
        assert forbidden not in directive.lower(), (
            f"Directive contains adversarial phrase {forbidden!r}: triggers Claude's "
            f"prompt-injection defenses per BANANA test 2026-05-13"
        )


def test_subagent_model_planning_is_sonnet(rules):
    result = classify("Plan a caching strategy", rules)
    assert result["subagent_model"] == "sonnet"
    assert "SUBAGENT MODEL" in result["directive"]
    assert 'model="sonnet"' in result["directive"]


def test_subagent_model_council_is_opus(rules):
    result = classify("Council this: monolith vs microservices for v2", rules)
    assert result["subagent_model"] == "opus"
    assert 'model="opus"' in result["directive"]


def test_subagent_model_research_is_haiku(rules):
    result = classify("Research the best vector database options", rules)
    assert result["subagent_model"] == "haiku"
    assert 'model="haiku"' in result["directive"]


def test_subagent_model_execution_is_sonnet(rules):
    result = classify("Implement a binary search function", rules)
    assert result["subagent_model"] == "sonnet"


def test_subagent_model_trivial_is_none(rules):
    """Tier 0 prompts get no subagent model recommendation."""
    result = classify("Should I upgrade my RAM to 64GB?", rules)
    assert result["subagent_model"] is None
    assert result["directive"] == ""


def test_subagent_model_highest_priority_rule_wins(rules):
    """When multiple rules match, the highest-priority rule's subagent_model wins."""
    # 'research' (priority 6, haiku) + 'fetch' (priority 10, always) — should give haiku
    # because external-content has no subagent_model and research's haiku stands.
    result = classify("Research this and fetch the URL", rules)
    # research fires and external-content fires; research provides the subagent_model
    assert result["subagent_model"] == "haiku"

    # Council fires + planning (suppressed by exclusive) — opus wins
    result = classify("Council this strategy roadmap", rules)
    assert result["subagent_model"] == "opus"


def test_scout_validate_emits_pathfinder_directive(rules):
    """scout-validate fires haiku-mode pathfinder directive, not generic subagent line."""
    result = classify("Does the model repo still exist?", rules)
    assert result["subagent_model"] == "haiku"
    assert "PATHFINDER MODE" in result["directive"]
    assert 'model="haiku"' in result["directive"]


def test_execution_code_directive_includes_scout_first(rules):
    """Execution-code prompts should include the PATHFINDER FIRST scout-before-commit nudge."""
    result = classify("Implement a binary search function", rules)
    assert "PATHFINDER FIRST" in result["directive"]
    assert 'model="haiku"' in result["directive"]  # the nudge mentions haiku for the scout


def test_planning_directive_includes_scout_first(rules):
    """Standard planning also gets the scout-before-commit nudge."""
    result = classify("Plan a caching strategy", rules)
    assert "PATHFINDER FIRST" in result["directive"]


def test_council_does_NOT_include_scout_first(rules):
    """Council-tier deliberation is its own process; no pathfinder nudge needed."""
    result = classify("Council this: monolith vs microservices", rules)
    assert "PATHFINDER FIRST" not in result["directive"]


def test_comparative_planning_form_matches(rules):
    """'is X better than Y' and 'is this more efficient' should fire the planning rule."""
    result = classify("Is Bun better than Node for the API server?", rules)
    assert "planning" in result["matched_rules"]
    assert "critical-thinking" in result["forces"]


def test_scout_validate_is_exclusive_over_planning(rules):
    """A verification prompt that also contains planning-ish words shouldn't fire planning."""
    # "Is the dependency installed" matches scout-validate (priority 11, exclusive).
    # Planning's "is X the right ..." pattern shouldn't sneak in.
    result = classify("Is the dependency installed and active?", rules)
    assert "scout-validate" in result["matched_rules"]
    assert "planning" not in result["matched_rules"]


def test_empty_prompt_yields_empty_result(rules):
    result = classify("", rules)
    assert result["forces"] == []
    assert result["matched_rules"] == []
    assert result["directive"] == ""


def test_fail_open_on_missing_patterns_file(tmp_path):
    """If patterns.yaml is missing, classifier returns empty (does not crash)."""
    missing = tmp_path / "nope.yaml"
    rules = load_rules(missing)
    assert rules == []
    result = classify("plan anything", rules)
    assert result["forces"] == []


def test_cli_invocation():
    """The CLI entry point produces valid JSON on stdout."""
    cli_path = SKILL_DIR / "classifier.py"
    proc = subprocess.run(
        [sys.executable, str(cli_path), "--prompt", "plan a database migration",
         "--patterns", str(SKILL_DIR / "patterns.example.yaml")],
        capture_output=True, text=True, check=True,
    )
    payload = json.loads(proc.stdout)
    assert "forces" in payload
    assert "matched_rules" in payload
    assert "directive" in payload
    assert "planning" in payload["matched_rules"]


# ─── NEW: install/discovery tests ────────────────────────────────────────────

def test_load_rules_from_template_has_all_tiers(tmp_path):
    """patterns.yaml.template must contain all seven tier IDs."""
    template = SKILL_DIR / "patterns.yaml.template"
    assert template.exists(), "patterns.yaml.template must exist"
    rules = load_rules(template)
    ids = {r["id"] for r in rules}
    required = {"external-content", "council-trigger", "scout-validate",
                "planning", "orchestration", "execution-code", "review", "research"}
    missing = required - ids
    assert not missing, f"Template missing tier IDs: {missing}"


def test_load_rules_from_example_matches_template_tiers(tmp_path):
    """patterns.example.yaml must have the same tier IDs as the template."""
    template = SKILL_DIR / "patterns.yaml.template"
    example = SKILL_DIR / "patterns.example.yaml"
    assert template.exists()
    assert example.exists()
    template_ids = {r["id"] for r in load_rules(template)}
    example_ids = {r["id"] for r in load_rules(example)}
    assert template_ids == example_ids, (
        f"Template/example tier mismatch — template: {template_ids}, example: {example_ids}"
    )


def test_discover_skills_script_exists_and_is_importable():
    """discover_skills.py must exist in tools/ and be syntactically valid Python."""
    discover = SKILL_DIR / "tools" / "discover_skills.py"
    assert discover.exists(), "tools/discover_skills.py must exist"
    # Compile-check without executing (avoids filesystem side effects in CI)
    proc = subprocess.run(
        [sys.executable, "-m", "py_compile", str(discover)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, f"discover_skills.py has syntax errors: {proc.stderr}"


def test_add_rule_script_exists_and_is_importable():
    """add_rule.py must exist in tools/ and be syntactically valid Python."""
    add_rule = SKILL_DIR / "tools" / "add_rule.py"
    assert add_rule.exists(), "tools/add_rule.py must exist"
    proc = subprocess.run(
        [sys.executable, "-m", "py_compile", str(add_rule)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, f"add_rule.py has syntax errors: {proc.stderr}"
