# auto-invoke logs

Three append-only JSONL files:

| File | Written by | Schema |
|---|---|---|
| `classifications.jsonl` | `userpromptsubmit.ps1` / `userpromptsubmit.sh` on every user prompt | `{ts, session, prompt_preview, matched_rules, forces}` |
| `invocations.jsonl` | `pretooluse.ps1` / `pretooluse.sh` on every destructive tool use | `{ts, session, event, tool}` |
| `errors.jsonl` | any hook when it catches an exception | `{ts, event:"error", stage, msg}` |

These files are intentionally JSONL (one object per line) so you can grep, jq, or `tail -f` them.

## Maintenance

- Truncate any file at will — losing log history doesn't break anything.
- Errors should be rare; if `errors.jsonl` grows, investigate which hook is crashing.
- Rotation isn't automated.
  - Windows: `Move-Item classifications.jsonl classifications-$(Get-Date -Format yyyyMMdd).jsonl`
  - macOS/Linux: `mv classifications.jsonl classifications-$(date +%Y%m%d).jsonl`
- Run when files exceed ~10 MB.
