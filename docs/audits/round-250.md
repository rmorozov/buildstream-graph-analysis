# Round 250 - a wide element keeps its width under the bst patch (UX-2670)

Run on 2026-12-22 on `claude/project-thread-stqdob`, base main `64df99f03`, main `b3d24cb11` merged in. Ruslan asked for
the issues that would spoil their full-project comparison to be fixed first; this is the one between builders and width.

```text
closed        UX-2670 (past a quarter of the slots a freed token goes to the running makes first)
filed         UX-2671 (four of 1600 patched walk seeds red, on main too),
              UX-2672 (a relayed `make -jN` keeps ready builds off the pool, on main too)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

22 real builds on this 4 CPU container, `--builders 8`, main against the change. The first wide element's span went from
75 / 66 / 73 s to 33 / 32 / 32 s beside 20 narrow ones, walls 97-109 s against 100-107 s. With four wide elements in a chain the
median wall went from 86 to 78 s, ranges touching. On the 300-element trial every C++ element got shorter (mean width
1.0 to 2.17), wall 323 against 333 s, one pair. No reading exists on more than 4 CPUs.

## The gates

- **Design and code**: breaker pass 1 found 1 High in version 1 (one build a grace left cores idle on short elements)
  and one Medium already on main; pass 2, on version 2, found none.
- **Mutations**: 11 of 11 red.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2670 | pass 1: 1 new High, 1 Medium, 3 Lows; pass 2: 0 Highs | 236k | 34 | 69.5 m | $2.48 |
| session | opus-5-6 | unknown | UX-2670 | modelled, designed v1-v2, built, 22 real builds; two rows filed | 295k | 82 | 80.9 m | $5.96 |

This document's commit ran with `BGA_SKIP_SELECTOR=1`: its dateline guard reads the first commit, which an uncommitted
document cannot have.

## Breaker Lows

- low · `tools/jobserver/bst_scheduler.py` · ordering · a vault churned by 0.01 s jobs lets a build past the floor now and then · `make of sleep 0.01`
- low · `tools/jobserver/bst_scheduler.py` · signal · after SIGTSTP and SIGCONT the grace is already spent · `kill -CONT`
