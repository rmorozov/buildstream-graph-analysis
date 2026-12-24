# Round 296 - the weekly mutation run reads its mutants and ends on time

Run on 2026-12-24 on `claude/project-thread-q8437z`, base main `f0105b946`: lane G2, the gates. `UX-3140` asked why the run no longer fits its
runner; its ledger said that most of what it published was never measured.

```text
closed        UX-3140, UX-3185, UX-3380
filed         UX-3380 (Medium, closed here), UX-3381 (Medium, open), UX-3382 (Low, open); UX-3383..UX-3389 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

Of the 48,265 survivors the ledger lists for 2026-12-14, 45,941 are mutants that never ran: `mutmut` stops at the first guard that is red in its
copy of the tree, and a module with more than ten guard files always had one. The run now leaves those tests out and says how many (`UX-3380`).

It then has far more to do, so it stops itself at 300 minutes on each of four runners, names what it left, and takes that up first the next week
(`UX-3140`). It no longer holds CI's records queue while it measures.

Two trials on GitHub's runners changed the fix twice: a guard that reads the `Makefile` as it is imported stopped five modules of eleven, and a
module's guards could take all of its time. `bga/cli.py` and `bga/findings.py` still read nothing, because `mutmut` turns each into a 30 MB
file (`UX-3381`).

The DTLTO width test took its sleepers' end from a clock; the link and the sleepers now wait for each other (`UX-3185`).

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | unknown | UX-3140, UX-3185, UX-3380 | 3 rows closed, 1 of them filed here | 235k | 48 | 20.5 m | $4.33 |
