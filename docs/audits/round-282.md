# Round 282 - recc beside the job pool

Run on 2026-12-23 on `claude/project-thread-x9dvz0`, base main `2595b00fd`: what recc does to the jobserver's token pool with a
shared cache, and what a build farm needs from it.

```text
closed        UX-1812, UX-2007, UX-2218, UX-3181
filed         UX-3180, UX-3182, UX-3183 (Medium), UX-3184 (Low); UX-3181 (High), closed here
moved         UX-2218 Low to Medium, before it closed
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was read

```text
CodSpeed x64, 11-serial-giant     recc cold s    recc cold + jobserver s  wall     starved
9,800 lines, run 51428157906      28.40-28.82    28.50-28.82              +0.4%    0.00 (0.41 when UX-2007 was filed)
1,800 lines, run 51430104467      9.73-9.94      10.88-10.96              +11.5%   0.00
```

The commands behind every figure of the round, its scripts and the logs' lines: [`data/round-282-recc/`](data/round-282-recc/commands.txt).

## What it found

The starvation UX-2007 was filed on is gone, and the controller's counts name `UX-2140`'s policy as the cause; no old-against-new
pair was run. What is left at 1,800 lines is short jobs that leave a pool of one token per core under-filled (`UX-3183`).

recc's `RECC_USE_JOBSERVER` returns the job's slot while buildbox-casd still compiles on the same host: 13 compilers on 4 slots
and a pool one token over. A sandbox in the pool now gets it empty (`UX-3181`). On a farm returning the slot is right, and
BuildStream 2.8.2 sends whole elements there or nothing (`UX-3182`). Ruslan chose single compiles sent by recc.

This document's own commit used `BGA_SKIP_SELECTOR=1`: the dateline guard reads the commit that adds it.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-3181, first code pass | no High, one Low, fixed | 93k | 18 | 31.9 m | $0.85 |
| breaker | opus-5-6 | high | UX-3181, second code pass | the fix holds; UX-3184 (Low, older) | 85k | 22 | 2.6 m | $0.92 |
| session | opus-5-6 | unknown | the readings, the fix, the rows | 4 rows closed, 4 filed and open | 454k | 101 | 35.4 m | $7.79 |

## Breaker Lows

- low · `tools/native_trace/bwrap_shim.py` · unrun-mode · stops · `--wrapper-dir-mode replace` hands a make before 4.4 a `fifo:` auth it cannot parse (`UX-3184`) · `replace, fifo, MAXJOBS=4: rc 2`
