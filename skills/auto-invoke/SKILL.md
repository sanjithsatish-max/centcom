---
name: auto-invoke
description: >
  auto-invoke, force skill invocation, mechanical routing, model routing, scout pattern,
  military hierarchy, central command, AUDIT line, pathfinder, prompt classifier.
  Forcing layer that classifies every user prompt and injects required skill/agent
  invocations via UserPromptSubmit + PreToolUse + Stop hooks. Replaces aspirational
  "automatically invoke X when Y" rules in CLAUDE.md with mechanically-enforced
  infrastructure. Use when the user asks about auto-invoke, central command, centcom,
  mechanical routing, skill routing, AUDIT: prefix, pathfinder mode, or scout pattern.
  Edit patterns.yaml to change which skills fire on which prompt classes.
---

# Central Command — Adaptive Auto-Invoke Setup

This skill sets up the **mechanical forcing layer** that makes your aspirational skill
invocation rules actually work. Instead of hoping Claude remembers "invoke llm-council
when planning" from a CLAUDE.md entry it might skip under context pressure, this layer
**classifies every prompt at hook time, injects a cooperative directive, and Claude
composes with it naturally.**

---

## What you're installing

Three Claude Code hooks that fire on every session:

| Hook | What it does |
|---|---|
| `UserPromptSubmit` | Classifies the prompt against `patterns.yaml`, injects a cooperative directive with required skill invocations |
| `PreToolUse` | Logs every destructive tool use; warn-only today, promote to blocking once catalog stabilizes |
| `Stop` | Reminds about `/graphify` and `/save` if the session accumulated >5 edits without them |

One configuration file you own:

| File | Role |
|---|---|
| `~/.claude/skills/auto-invoke/patterns.yaml` | **Source of truth.** Edit to change routing. Add/remove rules, adjust priorities, tune regexes. |

---

## Adaptive setup flow

When you invoke this skill, I will:

1. **Scan `~/.claude/skills/` for installed SKILL.md files** and parse each one's frontmatter to discover what skills are available.

2. **Propose a customized `patterns.yaml`** that routes your installed skills into the seven tier classes: `external-content`, `council-trigger`, `planning`, `orchestration`, `execution-code`, `review`, `research`, `scout-validate`.

3. **Ask you three questions** before finalizing (answers shape the output):
   - Which work classes should route through `critical-thinking`? (planning / execution / review / all / none)
   - Should `llm-council` fire automatically on planning prompts — expensive at ~$3-5/invocation — or only on explicit "council this" / strategic-stakes triggers? (recommend: explicit-only)
   - Do you want PATHFINDER FIRST scout-before-commit nudges on execution-code prompts? This spawns a cheap Haiku scout before committing Sonnet/Opus cycles. (recommend: yes for retry-heavy work)

4. **Generate the final `patterns.yaml`** at `~/.claude/skills/auto-invoke/patterns.yaml`.

5. **Write `.installed-skills.snapshot.json`** at `~/.claude/skills/auto-invoke/` capturing what was installed at setup time (used by `discover_skills.py` for drift detection).

6. **Prompt you to run the install script** to register the hooks in `~/.claude/settings.json`.

7. **Demonstrate firing on one real prompt** to prove the value loop before handoff.

---

## Step 1: Skill discovery

Run this to see what's installed:

```bash
python ~/.claude/skills/centcom/tools/discover_skills.py
# or on Windows:
python "C:/Users/<you>/.claude/skills/centcom/tools/discover_skills.py"
```

Or ask me: "scan my installed skills" — I will call `discover_skills.py` via Bash and parse the output.

Each SKILL.md that has YAML frontmatter with a `description` field gets parsed for trigger words (phrases like "Use when the user mentions X" or "invoke with $Y"). These trigger words become the raw material for per-tier regex patterns.

---

## Step 2: Tier classification

Skills are assigned to tiers based on their descriptions:

| Tier | Pattern class | Assigned when description contains |
|---|---|---|
| Security | `external-content` | fetch, scrape, URL, web, external content |
| Tier 2 | `council-trigger` | strategic, architecture decision, irreversible, multi-model |
| Scout | `scout-validate` | verify, check existence, availability probe |
| Tier 1 | `planning` | plan, design, approach, strategy |
| Orchestration | `orchestration` | multi-step, coordinate, parallel |
| Execution | `execution-code` | implement, build, fix, refactor, coder |
| Review | `review` | review, audit, adversarial, critique |
| Research | `research` | research, investigate, look up, gather |

---

## Step 3: Interview

Before generating `patterns.yaml`, I ask:

**Q1 — Critical-thinking scope:**
> "Which prompt classes should route through critical-thinking for a one-line AUDIT: verdict?
> Options: planning only (default) | planning + execution | planning + execution + review | all | none"

**Q2 — Council auto-fire:**
> "Should llm-council fire automatically on standard planning prompts (costs ~$3-5 per invocation),
> or only on explicit high-stakes triggers like 'council this', 'build vs buy', 'major architecture decision'?
> Recommended: explicit-only — council on every planning prompt will burn your budget fast."

**Q3 — Pathfinder scout nudge:**
> "Should I add PATHFINDER FIRST nudges to execution-code and planning prompts?
> This appends a directive to spawn a cheap Haiku scout before committing Sonnet/Opus
> cycles to external-state assumptions (file exists, API responds, dependency available).
> Particularly valuable if you work with downloads, external APIs, or frequently hit
> 'assumed X but X wasn't there' failures. Recommended: yes."

---

## Step 4: Generated output

After your answers, I produce:

1. `~/.claude/skills/auto-invoke/patterns.yaml` — your personal routing config
2. `~/.claude/skills/auto-invoke/.installed-skills.snapshot.json` — snapshot of discovered skills
3. Instructions to run `scripts/install.ps1` (Windows) or `scripts/install.sh` (macOS/Linux)

---

## Step 5: Proof-of-fire demo

I will run the classifier on one prompt you provide (or pick a representative one) and show:

```
$ python ~/.claude/skills/auto-invoke/classifier.py --prompt "plan a caching layer"
{
  "forces": ["critical-thinking"],
  "matched_rules": ["planning"],
  "subagent_model": "sonnet",
  "directive": "AUTO-INVOKE: In service of the user's request, invoke the following skills/agents before responding: critical-thinking. ..."
}
```

The `AUDIT:` line in my next real response is the proof the loop is live.

---

## How to add a new rule after setup

```bash
python ~/.claude/skills/centcom/tools/add_rule.py \
  --skill my-new-skill \
  --triggers "deploy,ship,release,push to prod" \
  --tier execution-code \
  --reason "Deployment prompts should gate on coder + critical-thinking"
```

This appends a validated YAML entry to `patterns.yaml` and adds a test case.
Run `pytest ~/.claude/skills/auto-invoke/tests/` to confirm no regression.

---

## How to debug a misfire

```bash
# What did the classifier decide on recent prompts?
powershell -File ~/.claude/skills/centcom/tools/audit.ps1 -Last 5    # Windows
bash ~/.claude/skills/centcom/tools/audit.sh --last 5                 # macOS/Linux

# Trace a specific prompt without running the full hook:
python ~/.claude/skills/auto-invoke/classifier.py --prompt "the prompt that misfired"
```

The classifier is intentionally dumb — if the regex doesn't match, the pattern is wrong.
Edit `patterns.yaml`, re-run tests, done.

---

## How to roll back

Comment out the three hook entries in `~/.claude/settings.json` under
`UserPromptSubmit`, `PreToolUse`, `Stop`. No data is lost; logs remain on disk.
Re-enable by un-commenting. Or run `scripts/uninstall.ps1` / `scripts/uninstall.sh`.

---

## Why cooperative directives (not adversarial overrides)

Per the BANANA test (2026-05-13): directives that frame themselves as serving the
user's request compose with Claude's reasoning at ~4.5/5 compliance rate. Directives
that frame themselves as overriding the user trigger prompt-injection defenses and
get rejected — which is exactly the right behavior, and why this plugin never uses
adversarial phrasing.

The forcing mechanism is cooperation, not override.

---

## What's deferred to v2

- **Haiku LLM classifier fallback** for ambiguous prompts. Add only if regex misfires exceed ~20% after 2 weeks of logged use.
- **Skill-chain composition** (`requires` / `composes_with` fields in patterns.yaml schema are reserved but not implemented).
- **Web UI for `patterns.yaml`** — edit rules via a local dashboard instead of YAML.
