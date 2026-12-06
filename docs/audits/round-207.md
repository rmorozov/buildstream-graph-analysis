# Round 207 - the workflow review before the pilot lanes: UX-1904..UX-1908 closed

Run on 2026-12-06 on `claude/project-thread-pum9jz`, base #398's head `33722626f` (it is merging; round 206 is its
document). The session wrote every row itself, with no subagent. The gate (`make push-check`) and the push are the
session's; this document is written before them.

```text
closed        UX-1904 UX-1905 UX-1906 UX-1907 UX-1908 (five rows; moved in closed/0013.md, opened because 0012 was full)
filed         none
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

The review read lanes 197-206: 37 rows closed and 68 filed, and 7 reopened by two reverts. The lanes that were
designed first converged (#398's gate went four passes, finding 3, then 1, then 0); the lanes that patched each
finding did not (round 203 and #392). Of the 64 open code rows UX-1741..1925, 44 came from breaker passes, 30 of
them in code the lanes wrote. Ruslan took all five proposals on 2026-12-06 and declined the paired reading for this
week's token budget. Doc: https://claude.ai/artifact/Q4aB6HKicQHbaT9PZuoCmu.

## What closed

- `UX-1904`: the architect's Decision carries `Proof:`; the breaker's design pass is pasted as `## Attacks`;
  `dev_breaker_due.py --design` refuses a systems row with neither, and a row with no Decision.
- `UX-1905`: the breaker opens with `new Highs: N` and tags each failure `new` or `pre-existing`; after two passes
  with a new High in the lane's code, the lane goes back to the architect.
- `UX-1906`: `dev_track_model.py` reads the model from the Decision (sonnet high; opus medium for the hook, spine,
  token client, shutdown and lifecycle; haiku at `Size:` 20 or fewer); `implementer.md` defaults to sonnet at high.
- `UX-1907`: a fix in systems code names the invariant it restores (`Restores:`) in `codex-reviews.md` and the
  breaker's brief.
- `UX-1908`: `dev_track_cost.py --ledger --agent session` writes a lane's own row; from round 208 every row carries
  a versioned model and a `$` cost.

## Deviations

- `UX-1904`'s first draft printed `designed` for a task with no Decision (UX-1860): a missing Decision read as
  "outside systems code". Its own close command showed it; the refusal and its guard landed before the commit.
- The session's row is priced mid-session, before the gate and the push, so it reads low; that is why the rule
  starts at round 208.

- One commit for five rows: `CLAUDE.md`, `rules.md` and the briefs carry lines of several rows each, so a split
  would cut lines rather than tasks.

## Agents

No subagent ran: the session wrote, measured and mutated every row itself.

| role | model | effort | task | outcome | tokens | tool calls | wall |
|---|---|---|---|---|---|---|---|
| session | opus-5-5 | unknown | `UX-1904`..`UX-1908` | five rows closed; $10.40 at the time it was priced | 327k | 140 | 42.3 m |
