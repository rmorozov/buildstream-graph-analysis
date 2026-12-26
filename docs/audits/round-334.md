# Round 334 - tell the truth about the job pool

Run on 2026-12-26 on `claude/project-thread-ifxjmy`, base main `13addcc87`. Ruslan chose all four threads of the evening's batch; this one starts from what the report of a real build said
about the pool, and it was wrong.

```text
closed        UX-3940 (filed here, High)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was read

Four freedesktop-sdk captures of the day, 4 vCPU, `jobserver=auto`. All 25 sandboxes of each joined the pool. The report said "outside the pool" of 11 elements, because every element has the
same `build-root` and the row goes by it. It now names each row by its sandbox: none is outside, in all four.

## Breaker Lows

- low · `bga/cli.py` · identity · wrong-figure · a pinned row that no element can be placed for, and that has no owners, refuses the `max-jobs` advice to nobody, on main too · `candidates: [], decision: pinned`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | - | UX-3940 | no High; five Mediums and three Lows, each reproduced; seven repaired | 122k | 18 | 32 m | $1.25 |
| session | opus-5-6 | - | UX-3940 | one High closed | 502k | 75 | 25.6 m | $7.52 |

## Checks

The 86 test files that name the job pool or the vCPU readers: 2,864 passed, 9 skipped; the two that failed (a missing `bwrap` on the host, a field not yet declared for the bundle) pass since.
