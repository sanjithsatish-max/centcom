# Military Hierarchy

Central Command organizes work into five divisions, each mapped to the model tier that's cost-appropriate for its job.

## The five divisions

| Division | Model | Role |
|---|---|---|
| **Scout** | Haiku | Pathfinding, dependency checks, file/API existence probes, "does X work" verifications |
| **Infantry** | Sonnet | Standard code execution, single-file edits, routine implementation, refactors with clear scope |
| **Armor** | Opus | Heavy/complex execution: multi-file refactors, novel algorithm design, security-boundary changes, foundation code |
| **Field Commander** | critical-thinking (Tier 2) | Standard planning with audit visible: "plan X", "design Y", "is A better than B" |
| **Command Center** | llm-council (Tier 3) | Strategic, irreversible decisions: "council this", "major architecture", "build vs buy", "primary stack" |

The metaphor isn't decorative. It encodes the right routing decision for each prompt class:

- A scout doesn't need armor. Don't burn Opus tokens to check if a file exists.
- Tanks don't lead the charge. Don't commit Sonnet/Opus reasoning to a path that hasn't been verified.
- The Command Center doesn't deploy on every patrol. Don't summon a 5-advisor council for "should I upgrade RAM?"

## When to deploy each

### Scout (Haiku)

Fires on prompts asking to verify external state:
- "Does this file/directory/binary exist?"
- "Is this dependency installed / downloadable / fresh?"
- "Does this API endpoint respond with the expected shape?"
- "Does this CLI flag work in this version?"
- "Can I access this URL from this network?"

The scout's report is **YES/NO + one-line evidence**. Not a plan, not an analysis. Just the probe result.

### Infantry (Sonnet)

Fires on execution-code prompts:
- "Implement a binary search function"
- "Fix the off-by-one in the loop"
- "Build a feature flag system"
- "Refactor the auth module"

The body of standard engineering work. Sonnet is the right tier — capable enough for the reasoning, cheaper than Opus.

### Armor (Opus)

Heavy lifts that justify the price tag:
- Multi-file refactors crossing module boundaries
- Novel algorithm design
- Security-boundary changes
- Foundation code other code will build on

Not auto-routed by default — usually the user invokes Opus manually for these. The classifier's `subagent_model: opus` is set for the council-trigger rule (strategic deliberation justifies the depth).

### Field Commander (critical-thinking, Tier 2)

The pre-commit audit. Fires on standard planning prompts:
- "Plan an approach for caching"
- "Design the API response shape"
- "Is Bun better than Node for this project?"

Output is short: `AUDIT: <verdict> -- <one-sentence rationale>`. The full procedure runs internally but isn't narrated. The verdict line is your proof of fire.

### Command Center (llm-council, Tier 3)

The expensive ceremony — five advisors, peer review, chairman synthesis. ~$3-5 per invocation, ~250k tokens.

Only fires on:
- Explicit triggers: "council this", "pressure-test", "war room", "stress-test", "debate this"
- Strategic signals: "build vs buy", "architecture decision", "major refactor/migration/rewrite", "hard to reverse", "irreversible", "long-term commitment", "primary stack/database/framework", "tech stack decision", "go-to-market", "monetization strategy", "pricing strategy", "standardize on"

Do NOT route every planning prompt through council. Routing rate limiting through council burns the budget in ~10 prompts.

## The PATHFINDER directive

For execution-code and planning prompts, the injected directive includes a **PATHFINDER FIRST** nudge: before milestone tool calls that depend on external-state assumptions, spawn a Haiku scout to verify first.

For explicit verification prompts (scout-validate rule), the directive is **PATHFINDER MODE**: don't engage Sonnet/Opus reasoning at all — route directly to a Haiku scout.

The military metaphor isn't precious. It's a routing decision tree. See [pathfinder.md](pathfinder.md) for the full scout-pattern doc.

## Sub-agent token accounting

A nuance that matters for cost discipline:

When the parent session spawns sub-agents (via Claude Code's Agent tool), the sub-agents run in **separate context windows**. The parent sees only the sub-agent's final result, not its transcript. This:

- ✅ Saves the parent's context budget (good for keeping the main Opus session lean)
- ❌ Multiplies total token consumption ~4-7× (each agent has its own context)

Net win when the alternative is bloating the main context with verbose research/exploration. Net loss when the alternative is Sonnet succeeding in 10 seconds without the overhead.

The hierarchy is an effort-routing system, not a parallelism mandate. Don't dispatch every step to a sub-agent.

## What flips a prompt's tier

| Word in prompt | Tier flip | Why |
|---|---|---|
| "council this", "pressure-test", "stress-test" | → Command Center | Explicit invocation |
| "build vs buy", "primary database", "hard to reverse" | → Command Center | Strategic stakes |
| "architecture decision", "major refactor/migration/rewrite" | → Command Center | Big-bet language |
| "plan X", "design Y", "is A better than B" | → Field Commander | Standard planning |
| "implement", "build", "fix", "refactor" | → Infantry | Execution work |
| "does X exist", "is Y installed", "verify if/whether" | → Scout | Verification probe |
| Nothing matches | → Tier 0 (just answer) | Trivial — no ceremony |

All of these are tunable. Edit `patterns.yaml`. The classifier is dumb regex; if a rule didn't fire, the pattern didn't match.

## Configuring the hierarchy for your work

The adaptive install flow (see [customizing.md](customizing.md)) asks you which work classes you want forced through critical-thinking, whether council should fire automatically on planning prompts or only on explicit triggers, and whether the scout-first nudge applies to execution-code.

If you change your mind later, edit `patterns.yaml` directly or run `centcom regen` to re-derive rules from your current skill catalog.
