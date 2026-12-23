# Round 273 - the pool's memory limit after a lull (lane M)

Run on 2026-12-23 on `claude/project-thread-tv3xdf`, base main `fa46ef014`. Ruslan queued lane M behind PR 474, asked for an advisor
during it, and proposed the fourth route.

```text
closed        none
filed         UX-3040 (Medium: the report does not say memory kept the pool narrow)
stays open    UX-2667, with four routes measured; the next step is the owner's
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

No design was built. Four routes were tried in the model, on the real controller, and each is killed where main finishes:

```text
route                               restores the width             killed where main lives
a rule on this build's past         -                              2 to 3 tokens past main's pool
the plan's job sizes                yes, 1043 elements for 471     when the plan is of another commit
suspending jobs as they grow        yes, pool 15 for 7             when a job outgrows a tick, 16 GiB in 1 s
a check as a job starts, by         yes, 31 jobs for 5             when a command is first large after a lull
command (Ruslan's, `make -l`)
```

The fourth also survives a kill main has, giants of a known command with no lull before them. Its design went to Codex and was sent back: a large command that
grows past its largest is enough to kill it (7 GiB after 6), and no bookkeeping repairs that.

The one change is a test: a lull after one large job leaves the pool no wider than every slot may need. Round 261's
refuted route passed the gate's 236 tests and fails it in three of four cases. The figures are in `UX-2667`.

## Mutations

Round 261's patch, 3 of 4 cases red; an unread token never drained, 4; each large job counted once, 4; two more jobs in reserve, 4.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| advisor | fable-5-2 | unknown | UX-2667 | leave it and document; named a third route, suspending growth, and what kills it | 104k | 10 | 6.6 m | $1.94 |
