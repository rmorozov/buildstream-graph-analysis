# Round 331 - a report that fits a large build

Run on 2026-12-26 on `claude/project-thread-2jsgkw`, base main `ff96efc7c`. Ruslan picked all four lanes of the batch; this one took what the Plane 2 report
costs in memory and time as a build grows.

```text
closed        UX-3782   the report's memory per process, now with a budget
              UX-3781   the pool escapes read in the pass that is made anyway
              UX-3293   the opened-files reader, per process and per staged file
filed, open   UX-3860   four slower readers that stay, each measured
unused        UX-3861..3879
```

## What was measured

- 2M processes, the report unchanged: the parent held 1,844 MB and holds 340 MB. With 30% of the commands seen once, as a real freedesktop-sdk capture has,
  2,667 MB and 732 MB. All report processes at once: 4,375 MB and 2,693 MB.
- 237,059 processes with `--jobserver`: the report took 45.6 and 49.1 s on `e9256cf33`, and takes 24.8 and 35.2 s.
- The budget: 255 bytes a process in the parent, 35 in the opened-files reader, 1,130 in a fold worker, and 745 and 128 calls. A generated log reads it.
- No real capture at this size was read. The logs are generated from a real capture's lines.

## What a user sees that is new

- An escape's `descendant_cpu_us` counts a child that ended before the log first named a pool. It was null there.
- The rows of `jobserver_escapes` stand in another order: by pid, and elements by when their sandbox last wrote.
- `serial_wall_under_jobs_one_s` can move where two `make -j1` of one element start and end at the same instant. It depended on the row's place before.
- A pid or counter past 64 bits, which only a damaged line holds, reads as the largest that fits.

## Checks

Seven readers, one of them before the build. One High, in the design. The built change had none: its faults were a comparison of declared and used files
10 to 37 times slower than main in two shapes, then holding twice main's memory in a third, and damaged lines read otherwise than on main in 394 of 20,000
logs. All are fixed and guarded. The last fix was read by no other reader, only by 75,000 random trees against a reading of every tail.
The mutations are in the task files.

## Breaker Lows

- low · `tools/bst_native_build_tracer.py` · scale · slow · one shared shim pid puts the opened-files reader back on its expression, 0.72 s against 0.60 s · `30,000 processes`
- low · `tools/bst_native_build_tracer.py` · scale · slow · each shard reads the whole jobserver ledger, 1.25 s of CPU a shard · `400,000 rows`
- low · `tools/bst_native_build_tracer.py` · scale · slow · a path that shares its last two components with a staged file costs a search per consumer and dependency · `20 x 10, 5,000 sN/fN.js each side`
- low · `tools/bst_native_build_tracer.py` · identity · wrong-figure · in a damaged line `pid=06` is counted as pid 6 · `OPENS pid=06`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | - | UX-3782 | the design: one High, the spine's lines aged a sandbox and lost an escape | 181k | 32 | 15.2 m | $2.36 |
| verifier | haiku-5-5 | high | UX-3781 | blind pass: twelve quality findings, stale numbers in the designs | 259k | 90 | 28.2 m | $1.00 |
| guard-auditor | haiku-5-5 | - | UX-3782 | 24 tests read; the budget log had no program an owner is named by | 158k | 70 | 26.3 m | $0.45 |
| verifier | sonnet-5-6 | high | UX-3782 | hold: lint red, damaged heads read otherwise, one held partial unguarded; all fixed | 1107k | 91 | 83.7 m | $4.77 |
| breaker | opus-5-6 | - | UX-3782 | the built change: no High; declared-vs-used slower, fixed | 232k | 56 | 30.8 m | $3.37 |
| breaker | opus-5-6 | - | UX-3293 | the fixes: no High; files of one name slower, a sum past 64 bits, fixed | 186k | 22 | 17.4 m | $1.54 |
| breaker | opus-5-6 | - | UX-3293 | the second fixes: no High; a set for each of a consumer's own files, fixed | 66k | 19 | 5.9 m | $0.79 |
| session | opus-5-6 | - | UX-3782 | three rows closed, one filed | 1460k | 337 | 295.2 m | $27.32 |
