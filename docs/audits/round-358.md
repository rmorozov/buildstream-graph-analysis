# Round 358 - predictions beside real builds

Run on 2026-12-30 on `claude/project-thread-qrqg39`, base main `9f097c90c`. The third lane of the batch the owner chose that morning.

```text
closed        UX-1405 (High), UX-2282 (Medium), UX-4420 and UX-4421 (Medium, filed here)
unused        UX-4422 to UX-4439
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

**Four builders save about a fifth here, not two thirds.** Four commits were built with 1 and with 4 builders on the same free 4-core runner. The second to fourth builder save 13% to 23% of the time.
`bga` said 41% to 65%, because it added up the times of elements that had to share the cores. It now takes the wait for a core off each element and comes within 10% of the clock in all four (`UX-1405`). Two of them were built with 2 and 3 builders as well: 2 builders are as fast as 4.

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

Written at 14:14 UTC, with three pairs read and 4f056efc still building. The three pairs gave the rule: each element's time less its processes' wait for a core, never under its CPU over the cores, never under the time it built alone, and with the run's own ratio where the wait was read for under half of the CPU.

On round 352's capture of 4f056efc the rule says 2,877 s with 1 builder where today's replay says 6,045 s. **The rule holds if, taken from the pair's own capture with 4 builders, it is within 15% of the measured time.**

## What the clock said

| commit | CPU | 1 builder, measured | 4 builders, measured | the old replay at 1 | the new replay at 1 |
|---|---|---|---|---|---|
| 255c7c61 | Xeon 6975P-C | 2,680 s | 2,095 and 2,061 s | 5,902 and 5,827 s | 2,845 and 2,833 s, 6% over |
| 2a2675bb | Xeon 6973P-C | 1,617 s | 1,409 and 1,394 s | 2,396 and 2,350 s | 1,631 and 1,600 s, 1% off |
| efeb09ef | Xeon 6975P-C | 1,655 and 1,660 s | 1,320 s | 2,997 s | 1,639 s, 1% under |
| **4f056efc** | EPYC 9V74 | 3,527 and 3,489 s | 2,801 s | 8,105 s | **3,832 s, 9% over** |

Run [52741873387](https://github.com/rmorozov/buildstream-graph-analysis/actions/runs/52741873387) built them; [`builders_pair.py`](data/round-358/builders_pair.py) prints the table's figures from its captures.

- **The second prediction holds.** The rule was written before 4f056efc ended and is 9% off it, on a CPU none of the first three had.
- **Prediction 1 holds in all four**: the old replay is 45% to 131% too long.
- **Prediction 2 fails in two of four.** The figure called the lowest is above the clock by 4% for 4f056efc, and by 1% in one of 255c7c61's two captures. So it is an estimate and not a bound, and the replay does not call it one.
- **Prediction 3 holds in all four**: the correction the replay already had changes nothing, because hardly any element builds alone for the 30 s it needs.

**The outside review found one more case.** Load from outside the build also makes its processes wait, and fewer builders do not remove that. So only the siblings' share of the wait comes off, by CPU used.
The six captures show 0.13 to 0.23 of 4 cores in use beyond the build's own figures, which is BuildStream and the kernel, so up to a tenth of the cores is not called outside load. The table is the same with and without this rule.

## A third prediction, for 2 and 3 builders

Between 1 and the measured count the replay draws a straight line, and for efeb09ef it now says that 2 builders beat 4 by 13%. Two commits are built again, with 4, 3, 2 and 1 builders on one runner. Written before that push, from the first run's captures:

| commit | 1 builder | 2 | 3 | 4 |
|---|---|---|---|---|
| 255c7c61 | 2,845 s | 2,319 s | 2,141 s | 2,118 s |
| efeb09ef | 1,639 s | 1,149 s | 1,150 s | 1,316 s |

**The straight line holds if, taken from the new run's own capture with 4 builders, 2 and 3 builders are each within 15% of the clock, and the best count by the replay is within 5% of the fastest build.**

**It holds.** Run [52773074684](https://github.com/rmorozov/buildstream-graph-analysis/actions/runs/52773074684), on an EPYC 9V45 and an EPYC 7763, each beside the replay of its own capture with 4 builders:

| commit | | 1 builder | 2 | 3 | 4 |
|---|---|---|---|---|---|
| 255c7c61 | clock | 2,598 s | 2,048 s | 2,029 s | 2,039 s |
| | replay | 2,785 s | 2,238 s | 2,117 s | 2,050 s |
| efeb09ef | clock | 2,592 s | 2,171 s | 2,221 s | 2,227 s |
| | replay | 2,740 s | 2,095 s | 1,954 s | 2,220 s |

- 2 and 3 builders are 4% to 12% off the clock, and the count the replay calls fastest is 0.5% and 2.3% behind the fastest build.
- **Two builders are as fast as four here**: the three counts are within 3% of each other in both. These runners have 2 real cores with two threads each.
- So the page's curve and the recommended count now use the same corrected times. On these captures the advice moves from "keep 4" or "lower to 3" to 3 or 2.

What is not shown: more than 4 cores, and elements with more jobs than cores.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-2282, UX-4420, UX-1405, UX-4421 | two rows filed, four closed | 1043k | 232 | 408.6 m | $19.21 |
