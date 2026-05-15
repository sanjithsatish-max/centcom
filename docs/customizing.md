# Customizing Central Command

The system is built around `patterns.yaml` as the source of truth. Edit it to change routing.

## The three loops

### Loop 1: tune existing rules

Most "wrong skill fired" or "no skill fired when it should have" issues are regex problems. The fix:

```bash
# What did the classifier see and decide on the prompt that misfired?
~/.claude/skills/auto-invoke/tools/audit.ps1 -Last 5

# Trace what a specific prompt WOULD classify as (without running the live hook)
~/.claude/skills/auto-invoke/tools/audit.ps1 -Prompt "your prompt here"
```

If the regex didn't match what you expected, edit it. The patterns file is human-readable YAML.

After editing, run the test suite to confirm nothing else broke:

```bash
python -m pytest ~/.claude/skills/auto-invoke/tests/
```

### Loop 2: add a new rule

When you install a new skill and want it auto-invoked on a prompt class:

```bash
python -m add_rule \
  --skill image-generator \
  --triggers "create an image,generate a graphic,design a logo" \
  --tier execution-code \
  --reason "image creation routes to image generator"
```

The `add_rule` tool:
1. Generates a regex from the trigger phrases (word boundaries, escaped special chars, case-insensitive)
2. Appends a rule to `patterns.yaml`
3. Adds a test case to `tests/test_classifier.py`
4. Runs pytest to confirm no regression

Tiers map to the military hierarchy:
- `scout` (Haiku) — verification probes; sets `subagent_model: haiku`, force list is empty
- `execution-code` (Sonnet) — code work; `agent-coder` + `critical-thinking`
- `planning` (Field Commander) — standard planning; `critical-thinking`
- `review` (Sonnet) — code review; `adversarial-review` + `agent-reviewer`
- `research` (Haiku) — research tasks; `agent-researcher` + `web-safety`
- `orchestration` (Sonnet) — multi-step coordination; `agent-orchestrator-task`
- `council` (Opus) — strategic decisions; `llm-council` + `critical-thinking`

### Loop 3: regenerate against current skill catalog

When you install new skills via plugin installs or hand-copies into `~/.claude/skills/`:

```bash
python -m regen_patterns
```

The regen tool:
1. Scans `~/.claude/skills/*/SKILL.md` and parses YAML frontmatter
2. Diffs against `.installed-skills.snapshot.json` (the catalog at install time)
3. For **new** skills: proposes draft rules with suggested tier and regex; you confirm before adding
4. For **removed** skills: warns about orphaned rules in `patterns.yaml`; offers to remove
5. For **tier moves** (you reassigned a skill from infantry to scout): prompts to confirm
6. Updates the snapshot and runs pytest

Run `regen_patterns` whenever you've installed/uninstalled skills since the last time. Output:

```
Discovered 134 skills (87 unchanged, 4 new, 0 removed).
NEW: agent-image-generator
  Suggested tier: execution-code
  Suggested triggers: "image|graphic|logo|illustration"
  Add to patterns.yaml? [y/N/edit]
```

## The patterns.yaml structure

```yaml
rules:
  - id: unique-rule-id            # appears in log/classifications.jsonl
    pattern: "(?i)\\b(word1|word2)\\b"  # Python regex; case-insensitive at the start
    force: [skill-id-1, skill-id-2]     # injected into the directive
    priority: 8                   # higher fires first
    exclusive: false              # if true, suppress lower-priority rules
    always: false                 # if true, immune to suppression (security)
    subagent_model: sonnet        # haiku|sonnet|opus — recommended for Agent calls
    reason: "Human-readable explanation"  # shown to Claude in the directive
```

### Priority and exclusive

When multiple rules match a prompt, all their force lists are unioned **unless** a high-priority rule sets `exclusive: true`. In that case, lower-priority non-`always` rules get dropped before unioning.

Use `exclusive: true` for tier boundaries:
- `council-trigger` (priority 12, exclusive) — strategic prompts shouldn't also fire the cheaper `planning` rule
- `scout-validate` (priority 11, exclusive) — verification prompts shouldn't also fire `planning` even if they contain "is X..."

Use `always: true` for security controls:
- `external-content` — web-safety scanning must fire on any external retrieval, regardless of what else is happening

## Suppressing a rule temporarily

Comment out the rule in `patterns.yaml` with `#` at the start of each line. The classifier ignores commented-out rules. Re-enable by uncommenting.

For permanent removal, delete the entry and its test case. Run pytest to confirm no test regressions.

## Adding a new tier

If the existing seven tiers don't fit your needs (e.g. you want a "documentation" tier with its own skill set), add a new rule with a fresh `id`. Pick a priority slot:

| Priority range | Purpose |
|---|---|
| 12+ | Strategic / exclusive (council, etc.) |
| 10–11 | Always-on or exclusive utility (external-content, scout-validate) |
| 7–9 | Standard tier rules (planning, execution-code, review, orchestration) |
| 4–6 | Specialized / lower-impact (research) |

## Disabling Central Command entirely

Two options:

**Soft disable (preserve logs and config):**
1. Comment out the three hook entries in `~/.claude/settings.json`:
   - `UserPromptSubmit`
   - `PreToolUse`
   - the auto-invoke `Stop` entry

**Hard disable:**
```bash
bash scripts/uninstall.sh   # Unix
pwsh scripts/uninstall.ps1  # Windows
```

The uninstaller removes the three hook entries but preserves your `patterns.yaml`, logs, and `~/.claude/skills/auto-invoke/` directory. Reinstall later without losing your customizations.

## What CANNOT be customized via patterns.yaml

The hooks themselves are fixed: `UserPromptSubmit`, `PreToolUse`, `Stop`. The classifier interface is fixed: prompt in, JSON out. The directive structure is fixed (AUTO-INVOKE prefix + AUDIT line + PATHFINDER variants).

If you need to change one of those, edit the hook scripts or `classifier.py` directly. That's not customization, that's modification — keep your fork in a branch so updates from upstream still apply.

## Telemetry / logging customization

The three log files (`classifications.jsonl`, `invocations.jsonl`, `errors.jsonl`) grow unbounded. If you want rotation:

```powershell
# Windows
Move-Item ~/.claude/skills/auto-invoke/log/classifications.jsonl ~/.claude/skills/auto-invoke/log/classifications-$(Get-Date -Format yyyyMMdd).jsonl
```

```bash
# Unix
mv ~/.claude/skills/auto-invoke/log/classifications.jsonl ~/.claude/skills/auto-invoke/log/classifications-$(date +%Y%m%d).jsonl
```

The hooks recreate the files on next event. There's no built-in rotation — JSONL is cheap to grep and trivial to manage by hand for single-user use.
