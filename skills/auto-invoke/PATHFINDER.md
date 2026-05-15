# PATHFINDER — Scout-Pattern Protocol

Auto-invoke layer addition: 2026-05-13. Documents the scout-first dispatch
pattern added to the classifier and `patterns.yaml`.

---

## What this achieves

Eliminates wasted Sonnet/Opus compute on external-state assumption failures
before any tool call is committed.

**Illustrative example:** Consider this scenario: a project needed to download a
speech synthesis model, hit version mismatches, tried an alternative (Kokoro),
and failed 3x verifying the download. Each retry at Sonnet tier: ~$0.05-$0.10.
A Haiku scout verifying "model card exists, latest files listed, repository
active" costs ~$0.001. The pattern buys both cost reduction and latency savings
on retry-heavy work. The invariant: _never let a Sonnet/Opus commit to an
external dependency it hasn't had scouted._

---

## The military hierarchy

| Division | Model | Role |
|---|---|---|
| **Scout division** | Haiku | Pathfinding, dependency checks, file/API existence probes, "does X work" verifications |
| **Infantry division** | Sonnet | Standard code execution, single-file edits, routine implementation |
| **Armored division** | Opus | Heavy/complex execution, multi-file refactors, novel algorithm design |
| **Field commander** | Tier 2 strategy | Strategic planning, architectural decisions |
| **Command center** | `llm-council` / Tier 3 | Multi-model deliberation on irreversible decisions |

Scouts report up. Infantry and armored divisions do not move until the scout
clears the path.

---

## When to deploy a scout (proactive)

Before any milestone tool call whose success depends on an external-state
assumption:

- "Does this file / directory / binary exist?"
- "Does this API endpoint respond / return the expected shape?"
- "Is this dependency installed / downloadable / at the expected version?"
- "Does this CLI flag exist in this version of the tool?"
- "Is this URL still serving the format I expect?"
- "Does this model card / registry entry exist and is the artifact fresh?"

Spawn via `Agent tool` with `model: "haiku"`. Pass a tightly scoped probe
prompt. Treat its return as a gate: green -> proceed; red -> re-plan before
committing Sonnet/Opus cycles.

---

## When NOT to scout (anti-overkill)

- Trivial work where Sonnet/Opus completes in seconds — scout overhead
  exceeds potential savings.
- Cases where _doing_ is the test: writing a complex regex, synthesizing
  an algorithm, generating a plan. No external state to probe.
- Pure in-memory or in-repo operations with no network or filesystem
  assumption outside the project tree.
- Capability-gap masking: Haiku may fail at something Sonnet would handle.
  A scout "no" requires interpretation — distinguish "actually blocked" from
  "Haiku couldn't reason about this." When in doubt, escalate to Sonnet
  with the scout's raw output attached.

---

## How it's wired

Three changes implement this pattern in the auto-invoke layer:

1. **`scout-validate` rule in `patterns.yaml`** — fires on verification
   prompts matching patterns like "does X exist", "is Y installed",
   "verify if/whether", "check if/whether". Sets `subagent_model: haiku`
   so the directive instructs a Haiku `Agent tool` call before proceeding.

2. **Extended `planning` rule regex** — catches comparative-question forms:
   "is X better than Y", "is this more efficient than", "is that the right
   move / call / approach". These are real planning prompts even though they
   don't use the word "plan".

3. **`PATHFINDER FIRST` nudge in `_build_directive`** — when the matched
   class is `execution-code` or `planning`, the emitted directive appends:

   > "Before milestone tool calls relying on external-state assumptions,
   > spawn a Haiku scout via `Agent tool` (`model: "haiku"`) to verify first.
   > Proceed to Sonnet/Opus only on green report. Skip when retry cost is bounded."

   The nudge is appended, not prepended — it does not override existing
   `agent-coder` / `critical-thinking` directives.

---

## What to validate after setup

Run these checks after ~1 week of usage:

- `log/invocations.jsonl` shows Haiku `Agent tool` calls _preceding_
  Sonnet/Opus `Agent tool` calls on prompts that matched `scout-validate`
  or `execution-code`.
- Retry rate on download-class work drops measurably. Correlate
  `log/classifications.jsonl` with tool-use logs; look for fewer consecutive
  failed Bash/PowerShell calls on the same resource.
- No false-positive scout overhead: trivial prompts (Tier 0) still show no
  Haiku scout in `invocations.jsonl`.
- Capability-gap calibration: when Haiku returns a blocking result, confirm
  the parent prompt correctly distinguishes "actually blocked" from
  "Haiku reasoning limit." Flag cases where escalation to Sonnet immediately
  resolved what Haiku reported as blocked.

Use `audit.ps1 -Last 20` (Windows) or `audit.sh --last 20` (macOS/Linux)
to pull a recent invocation trace.

---

## Rollback

Comment out the `scout-validate` rule in `patterns.yaml` and the
PATHFINDER FIRST nudge will also stop appearing (it only fires when
`execution-code` or `planning` rules match). The base auto-invoke layer
remains intact and unaffected.
