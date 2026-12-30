# Round 358 - predictions beside real builds

Run on 2026-12-30 on `claude/project-thread-qrqg39`, base main `9f097c90c`. The third lane of the batch the owner chose that morning.

```text
closed        UX-2282 (Medium), UX-4420 (Medium, filed here)
in progress   UX-1405 (High): the builds with 1 and with 4 builders are running
unused        UX-4421 to UX-4439
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

**`bga blast` names what BuildStream rebuilds.** For 69 of 73 real commits of freedesktop-sdk the two sets are the same, from 4 elements to 131. The other four have a cause each, all on the page:
[`cases/what-a-change-rebuilds.md`](../cases/what-a-change-rebuilds.md).

**The one element named too many was built.** An earlier check of 71 reviews found `components/cryptsetup.bst` in the prediction and not in the build, twice. The job's log has BuildStream building it, both times.
It has the same cache key as a second `filter` element that builds in the same second, and the log reader kept one task for each key. So the prediction was right and the measurement was wrong (`UX-4420`). 4 of 151 stored captures miss that element.
BuildStream's own count of built elements stood in the same capture and disagreed: 58 against 57.

## Predicted before the builds ran

Four commits, each built with 1 and with 4 builders on one free 4-core runner. Written before the first of these builds finished, from the captures of rounds 348 (2a2675bb) and 352, which built the same commits with 4 builders.

| commit | time with 1 builder, by today's replay | lowest it can be |
|---|---|---|
| 255c7c61 | 9,952 s | 4,396 s |
| 4f056efc | 6,045 s | 2,757 s |
| 2a2675bb | 3,889 s | 2,516 s |
| efeb09ef | 3,009 s | 1,518 s |

The replay (`bga sweep RUN --max-capacity 4 --plane2 plane2.json`) adds up the elements' own times. The lowest figure takes from each element the time its processes waited for a core (`cpu_time.per_element.runq_us` beside its CPU time).

1. With 1 builder every build ends more than 15% sooner than the replay says, because an element that has the four cores to itself is faster.
2. Every build ends between the two figures. A new runner may have another CPU, so both are taken again from the pair's own capture with 4 builders before they are held to this.
3. The replay's correction for lost time moves none of the four, as it moved none of 42 stored captures over 900 s.

## A second prediction, for the last pair

Written at 14:15 UTC, with three pairs read and 4f056efc still building. The three pairs gave the rule: each element's time less its processes' wait for a core, never under its CPU over the cores, never under the time it built alone, and with the run's own ratio where the wait was read for under half of the CPU.

On round 352's capture of 4f056efc the rule says 2,877 s with 1 builder where today's replay says 6,045 s. **The rule holds if, taken from the pair's own capture with 4 builders, it is within 15% of the measured time.**

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-2282, UX-4420, UX-1405 | one row filed, two closed; the builds of UX-1405 run | 395k | 92 | 36.3 m | $7.98 |
