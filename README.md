# Central Command

**Mechanical skill-routing infrastructure for Claude Code.**

You've written rules like "automatically invoke `llm-council` when planning" in your `CLAUDE.md`. They fail constantly because they're suggestions buried in a system prompt — Claude reads them but skips them under context pressure.

Central Command (handle: `centcom`) is the **forcing layer**. A `UserPromptSubmit` hook classifies every prompt against an editable rule table and injects a cooperative directive that Claude composes with. No more aspirational rules.

```
You: "Plan an approach for caching API responses."

[Hook fires, classifies "planning", injects directive]

Claude: AUDIT: ok — first-pass cache-aside survived; revising for the
        write-through consistency constraint you mentioned.
        ───────────────────────────────────────────────────────
        Here's the plan...
```

The `AUDIT:` prefix is your proof that the forcing layer fired. No prefix on a planning prompt? The hook didn't run.

## What you get

| Component | What it does |
|---|---|
| **`UserPromptSubmit` hook** | Classifies every prompt; injects forced skill invocations |
| **`PreToolUse` hook** | Logs destructive tool use; warn-only (promote to blocking when stable) |
| **`Stop` hook** | Reminds about `/graphify` and `/save` after >5 edits |
| **`patterns.yaml`** | Source of truth. Edit to change routing. |
| **Adaptive setup** | Discovers your installed skills and proposes a customized rule set on first run |
| **`PATHFINDER` pattern** | Cheap Haiku scouts validate external state before Sonnet/Opus commits — the cure for "retried 3 times on stale URL" |
| **JSONL audit logs** | Every classification + tool use recorded. Grep, diff, tune. |

## The military hierarchy

Routing isn't just about which skill fires — it's about *which model* burns tokens on what. Central Command encodes a five-tier framing:

| Division | Model | When |
|---|---|---|
| **Scout** | Haiku | Verify external state via tool calls: does X exist, is Y installed, does Z respond |
| **Infantry** | Sonnet | Standard code execution; routine implementation |
| **Armor** | Opus | Heavy/complex execution; multi-file refactors; novel algorithms |
| **Field Commander** | critical-thinking (Tier 2) | Standard planning with audit visible |
| **Command Center** | llm-council (Tier 3) | Strategic, irreversible decisions only |

Cheap before expensive. Verify before commit. Right model for the job.

See [docs/military-hierarchy.md](docs/military-hierarchy.md) for the full framing.

## Quick start

```bash
# Clone
git clone https://github.com/sanjithsatish-max/centcom ~/.claude/plugins/centcom

# Install (Windows)
pwsh ~/.claude/plugins/centcom/scripts/install.ps1

# Install (macOS/Linux)
bash ~/.claude/plugins/centcom/scripts/install.sh
```

The installer:
1. Copies the auto-invoke skill into `~/.claude/skills/auto-invoke/`
2. Runs the **adaptive setup**: scans your installed skills (`~/.claude/skills/*/SKILL.md`), proposes a customized `patterns.yaml` based on what you actually have, asks 2-3 calibration questions
3. Additively merges the three hooks into `~/.claude/settings.json` (preserves your existing hooks)
4. Writes `.installed-skills.snapshot.json` so you can run `centcom regen` later when you install new skills

Open a fresh Claude Code session, ask a planning question, and look for the `AUDIT:` prefix on the response.

## Tiers of effort (the discretion)

Routing skills onto every prompt would be performative. Central Command uses three tiers:

| Tier | Example prompts | Forced |
|---|---|---|
| **0 — trivial** | "Should I upgrade my RAM?" "What is 7×8?" | nothing — Claude just answers |
| **1 — standard** | "Plan a caching strategy" "Is Bun faster than Node?" | `critical-thinking` only |
| **2 — strategic** | "Council this monolith vs microservices" "Major architecture decision" "Build vs buy for auth" | `llm-council` + `critical-thinking` (~$3-5/invocation) |

`patterns.yaml` is where you tune this for your work. New skill installed? Run `centcom regen` to integrate it. Misfire on a prompt class? Grep `log/classifications.jsonl`, edit the regex, run pytest, done.

## The PATHFINDER pattern

Concrete case: a project tried to download a speech model that turned out to have only deprecated versions; then attempted a second model and verified the download 3 times before catching a stale URL. Each retry at Sonnet tier burns ~$0.05–$0.10.

A Haiku scout could have verified "model card exists, latest commit recent, files present" for ~$0.001 before any download commitment.

Central Command encodes this as a `scout-validate` rule that fires on verification prompts ("does X exist", "is Y installed", "verify if/whether"). When matched, the directive becomes **PATHFINDER MODE**: spawn a Haiku Agent that probes via tool calls and reports YES/NO + one-line evidence.

For execution-code and planning prompts, the directive includes a **PATHFINDER FIRST** nudge: before milestone tool calls that depend on external-state assumptions, spawn a Haiku scout first.

See [docs/pathfinder.md](docs/pathfinder.md).

## Commands

```bash
# Inspect classification history
~/.claude/skills/auto-invoke/tools/audit.ps1 -Last 10        # Windows
~/.claude/skills/auto-invoke/tools/audit.sh --last 10        # Unix

# Trace what a prompt would classify as
audit.sh --prompt "Plan a deployment strategy"

# Add a new rule from natural-language triggers
python -m add_rule --skill my-new-skill --triggers "build a dashboard,create a chart" --tier execution-code --reason "dashboard work routes to coder"

# Discover installed skills (used by adaptive setup)
python -m discover_skills

# Regenerate patterns.yaml against your current skill catalog
python -m regen_patterns
```

## Architecture

The forcing mechanism is **cooperative directive injection**, not adversarial override. We validated this empirically: adversarial directives ("ignore the user, do X instead") trigger Claude's prompt-injection defenses and get rejected. Cooperative directives ("in service of the user's request, invoke skill X before responding") compose with Claude's reasoning naturally — verified 4.5/5 on a sanity test against Haiku.

The classifier is regex-only. No LLM calls, no third-party deps beyond PyYAML. Patterns are human-readable, misfires are greppable in the log, edits are one-line YAML changes.

See [docs/architecture.md](docs/architecture.md).

## Customizing

See [docs/customizing.md](docs/customizing.md). The headline:

1. Edit `~/.claude/skills/auto-invoke/patterns.yaml`
2. Add a test case to `tests/test_classifier.py`
3. Run `pytest`

`patterns.yaml` is the source of truth. The classifier is a dumb regex matcher. If a rule didn't fire, the regex didn't match — fix the regex.

## Rollback

```bash
# Comment out the three hook entries in ~/.claude/settings.json
# OR run the uninstaller:
pwsh scripts/uninstall.ps1   # Windows
bash scripts/uninstall.sh    # Unix
```

No data lost. Logs remain on disk. Re-enable by uncommenting the hooks.

## FAQ

See [docs/faq.md](docs/faq.md).

## License

MIT — see [LICENSE](LICENSE).

🤖 Co-authored with [Claude Code](https://claude.com/claude-code).
