# FAQ

## Why didn't the AUDIT prefix fire on my prompt?

Check four things, in order:

1. **Is the hook registered?**
   ```bash
   grep -A 5 "UserPromptSubmit" ~/.claude/settings.json
   ```
   You should see the centcom hook command. If missing, the installer didn't complete — re-run `scripts/install.sh` (or `.ps1`).

2. **Did the hook fire but produce no directive?**
   ```bash
   ~/.claude/skills/auto-invoke/tools/audit.sh --last 3
   ```
   Look for a classification entry matching your prompt's timestamp. If the entry shows `matched_rules: []`, your prompt didn't match any rule — that's Tier 0 (trivial) and the empty directive is correct.

3. **Did the hook crash?**
   ```bash
   ~/.claude/skills/auto-invoke/tools/audit.sh --errors
   ```
   The hook is fail-open, so a crash produces no `AUDIT:` but doesn't break Claude. Errors land here.

4. **Are you in non-interactive mode (`claude -p`)?**
   Non-interactive Claude Code invocations may skip hooks by design. Test in an interactive session.

## Why is `llm-council` not firing on my planning prompt?

By design. Council costs ~$3-5 per invocation. The `planning` rule fires `critical-thinking` only — the audit, not the full deliberation. Council fires only on explicit triggers:

- "council this"
- "pressure-test"
- "war room"
- "stress-test this"
- "debate this"

Or strategic-stakes signals:
- "build vs buy"
- "major architecture decision"
- "hard to reverse"
- "primary database/framework/stack"

This was a deliberate calibration: routing every "plan X" prompt through council would burn a ~$50 project budget in ~10 prompts. If you want council on a casual planning prompt, prepend "council this:" to your message.

## Why is my Haiku scout reporting "blocked" on a task Sonnet would handle?

Capability-gap masking. Haiku has less reasoning depth — sometimes it can't interpret what it sees correctly. The PATHFINDER MODE directive asks for "YES/NO + one-line evidence" specifically so the parent can judge whether the "no" is real or a Haiku limitation.

If you see this happen frequently on a specific prompt class, that class probably shouldn't be routed to Scout tier. Edit `patterns.yaml` to move it to Infantry (Sonnet).

## My `patterns.yaml` got out of sync with my installed skills. What do I do?

```bash
python -m regen_patterns
```

This scans `~/.claude/skills/`, diffs against the install-time snapshot, and proposes rule additions/removals interactively. You confirm each change before it lands.

## Can I add rules without editing YAML by hand?

```bash
python -m add_rule \
  --skill <skill-id> \
  --triggers "phrase1,phrase2,phrase3" \
  --tier execution-code \
  --reason "why this routes here"
```

Generates the regex, adds the rule, adds a test case, runs pytest.

## Does this work with multiple Claude Code projects?

Yes. The hooks are registered at the user level (`~/.claude/settings.json`), so they fire across every project. The `patterns.yaml` is also user-level — same rules apply everywhere.

If you want project-specific rules, that's not currently supported. You could add a per-project `patterns.local.yaml` that merges over the user-level one, but the classifier doesn't do this today.

## Does this work with Claude.ai (web)?

No. Hooks are Claude Code (CLI) only. The classifier itself is portable Python — you could call it from your own Claude.ai wrapper, but the hook-based forcing layer is harness-specific.

## How do I know the cooperative-directive trick still works in newer Claude versions?

We validated it 2026-05-13 against Haiku with 4.5/5 compliance. The mechanism uses `additionalContext` in the `hookSpecificOutput` JSON shape, which is documented in Anthropic's hook spec. If Anthropic changes the spec, the hook scripts need an update — but the underlying principle (cooperative > adversarial directives) is rooted in Claude's safety training, which is stable.

If you see compliance drop, run a BANANA-style sanity test: have the hook inject a clearly-cooperative directive ("In service of the user's request, prefix your response with 'TESTOK:'") on five disjoint prompts. If <3/5 comply, file an issue.

## Why is the classifier regex-only? Why not Haiku-routed?

Regex is:
- Free ($0/prompt)
- Fast (5ms vs 500ms+)
- Diagnosable (`grep` the YAML; misfires are visible)
- Reversible (one-line edits)

A Haiku router would be more accurate on edge cases but adds latency, cost, and an opaque failure mode (you can't grep an LLM's decisions). If regex misfires exceed ~20% after two weeks of logged use, we'll add a Haiku fallback for ambiguous cases. The default is the cheap, debuggable path.

## How do I roll back without losing my customizations?

```bash
bash scripts/uninstall.sh
```

Removes the hook entries from `settings.json`. Preserves:
- `~/.claude/skills/auto-invoke/patterns.yaml` (your customized rules)
- `~/.claude/skills/auto-invoke/log/*` (history)
- All skill files

Reinstall later with `bash scripts/install.sh` to restore.

## What about my custom skills installed via plugins?

When you install a new plugin or skill, run `python -m regen_patterns` to detect it and propose rules. The discover tool reads `~/.claude/skills/*/SKILL.md` frontmatter — it doesn't care how the skill got there.

## Is there a v2 roadmap?

Three things are likely v2:

1. **PreToolUse blocking** (currently warn-only) — promote to actual gating once logs show stable patterns
2. **Haiku LLM classifier fallback** — for prompts that don't cleanly match any regex but are clearly planning/code/etc.
3. **Skill chains** — `patterns.yaml` already reserves `requires` and `composes_with` keys but doesn't implement them. Conditional rule firing.

None of these ship in v1 because each adds maintenance surface that needs justification from logged usage.

## I found a bug. Where do I report it?

GitHub issues: https://github.com/sanjithsatish-max/centcom/issues

Include:
- Output of `audit.sh --last 5`
- Your `patterns.yaml`
- The prompt that misbehaved
- Your platform (Windows / macOS / Linux)
