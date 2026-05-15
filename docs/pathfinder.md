# The Pathfinder Pattern

Cheap scouts before expensive commits. The cure for "retried 3 times on stale URL."

## The problem

A real failure mode: a project tried to download a speech model that turned out to have only deprecated versions. Then it attempted a second model and failed to verify the download three times before catching a stale URL.

Each retry at Sonnet tier burns ~$0.05–$0.10. Three retries = $0.15–$0.30 plus 30-60 seconds of latency, and the same predictable failure mode would have shown up on call #1 if anything had bothered to *check* before committing.

A Haiku scout could have probed "model card exists, latest commit recent, files present" for ~$0.001 before any download commitment. The expensive model's value is in the *reasoning* — not in tool-call probing that any model can do.

## The pattern

Before milestone tool calls that depend on external-state assumptions, spawn a Haiku Agent that:

1. Runs the actual tool calls (`Read`, `Bash`, `WebFetch` as appropriate)
2. Reports back a single sentence: **YES/NO + one-line evidence**
3. Does not engage in reasoning or analysis

Only commit Sonnet/Opus reasoning after a green scout report.

## When to deploy a scout

**Yes, scout first:**
- Does this file/directory/binary exist?
- Does this API endpoint respond with the expected shape?
- Is this dependency installed / downloadable / fresh?
- Does this CLI flag exist in the installed version?
- Is this URL still serving the format I expect?
- Are the required environment variables set?
- Does this command return zero on this machine?

**No, skip the scout:**
- Trivial work where Sonnet/Opus succeeds in seconds anyway (overhead > expected savings)
- Cases where *doing IS testing* — writing a complex regex, synthesizing a plan
- One-tool-call retry: if the failure mode is "try the command once, fix on error," scouting adds round trips without saving anything
- Capability-gap risk: tasks where Haiku might lack the reasoning to interpret what it sees correctly

## How Central Command encodes it

Two mechanisms in `patterns.yaml`:

### 1. The `scout-validate` rule (PATHFINDER MODE)

Fires on explicit verification prompts. Pattern catches phrases like:
- "does X exist"
- "is Y installed"
- "verify if/whether"
- "check if/whether"
- "can I access/use/find"

When matched, the directive becomes **PATHFINDER MODE**:

> This prompt is asking to verify external state. Do NOT engage Sonnet/Opus reasoning to speculate — spawn a Haiku Agent that probes the actual state via tool calls, then report a single sentence: YES/NO + one-line evidence.

### 2. The PATHFINDER FIRST nudge on execution-code and planning

For broader execution prompts that *might* hit external-state assumptions, the directive appends:

> Before milestone tool calls that depend on external-state assumptions (file/dir existence, API behavior, library availability, command flags, dependency freshness), spawn a Haiku Agent (model="haiku") to verify FIRST. Only commit to Sonnet/Opus reasoning after a green scout report. Skip scouting when retry cost is bounded (one tool call away) or when doing IS testing.

This is **discretionary** — Claude decides whether to scout based on the actual task. The directive nudges, doesn't force.

## What v1 ships as discretionary, what v2 might mechanize

Current implementation is suggestion-level: the directive tells Claude to scout, Claude decides. After two weeks of usage, the logs in `log/invocations.jsonl` will show how often scouts actually fired vs got skipped.

If the skip rate is high on tasks that subsequently retried — i.e., Claude ignored the nudge on cases where it would have helped — promote to mechanical enforcement: a `PreToolUse` hook that *requires* a recent Haiku invocation in `invocations.jsonl` before allowing a Sonnet/Opus Agent spawn on execution-code prompts.

That's a v2 build. The minimal version (directive-only) is the right starting point because:
- It's reversible (one-line `patterns.yaml` edit)
- It generates the evidence to make the promotion decision
- It avoids the deadlock risk of premature `PreToolUse` blocking

## Failure mode to watch for

**Capability-gap masking.** Haiku might report "blocked" on a task Sonnet would handle. If the parent prematurely abandons a viable path because the scout couldn't reason through it, the pattern net-loses.

The mitigation in PATHFINDER MODE language: the scout reports **YES/NO + one-line evidence**. The evidence lets the parent decide:
- "NO — the URL returned 404" → genuinely blocked, abandon
- "NO — couldn't parse the page format" → maybe Haiku-specific; consider retrying at Sonnet

Interpret scout reports cautiously. Treat them as one data point, not gospel.

## Validating it's working

After a week of usage:

```bash
# How often did scout-validate fire?
grep '"matched_rules":\["scout-validate"' ~/.claude/skills/auto-invoke/log/classifications.jsonl | wc -l

# How often did Haiku Agent calls precede Sonnet/Opus ones?
# (requires the parent to log its model choice on Agent spawns — future enhancement)

# Retry rate on download/verification operations — compare before/after
```

If the rate is meaningful (>5/week) and you've stopped seeing 3x-retry burns, the pattern is paying off. If scouts fire but Claude ignores their reports, tune the directive language.
