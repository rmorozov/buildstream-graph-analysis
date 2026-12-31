# Round 364 - what the job pool saves on a small host

Run on 2026-12-30 on `claude/project-thread-9eqppv`, base main `f3c564b37`. The first lane of the batch the owner chose that night.

```text
filed         UX-4520 (High), UX-4521 to UX-4523 (Medium)
closed        all four
unused        UX-4524 to UX-4539
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## Expected before the builds ran

Written and pushed before the first of these builds started. Three freedesktop-sdk changes, each built the six ways of [`UX-4520`](../backlog/scenarios/UX-4520-the-job-pool-has-no-control-that-costs-nothing.md) on one 4-core runner, twice.

Where the seconds come from: round 358's captures give each element's time and CPU when it built alone. A small model starts the elements in the graph's order, shares 4 cores among those that run, and adds 14% CPU where four builders with four jobs crowd each other.
It says 1,898 s for `4x4` of 255c7c61, and the clock said 2,095 s, so it is about 10% short. Only the ratios are used.

| change | `4x4` | `4x4+pool` | `4x1` | `2x4+pool` | `2x4` | `2x2` |
|---|---|---|---|---|---|---|
| 255c7c61 | 1 | 0.90 | 1.68 | 0.93 | 0.96 | 0.96 |
| 2a2675bb | 1 | 0.96 | 2.58 | 0.94 | 0.96 | 1.31 |
| efeb09ef | 1 | 0.90 | 1.91 | 0.89 | 0.92 | 0.97 |

1. **The pool with 4 builders is faster than without it, by 3% to 12%**, in each of the three changes, mean of its two runners.
2. **It takes 5% to 14% less CPU**, by the host's own count.
3. **`--max-jobs 1` is no substitute here: it is over 25% slower than `4x4` in each change.** These changes end in a chain of wide elements (`gtk3`, `pipewire`, `libcamera`), and one job each leaves three cores idle there. The plan of the batch said the opposite, that it saves as much as the pool.
4. **With 2 builders the pool adds little**: `2x4+pool` is within 5% of `2x4`.
5. **The pool lowers the peak of memory in use by under 1.5 GB**, and no build comes near the 16 GB of the runner.
6. The first and the last `4x4` of a job are within 3%.

What would change the advice: if 1 fails, the pool is worth nothing at this size. If 3 fails, `--max-jobs 1` gives it for free.

## What the builds took

Run 52857388475, six jobs, 37 builds, every one with exit 0. Builds of one job are compared with the mean of its own two `4x4` builds, because one runner is not as fast as another.

```text
$ python3 docs/audits/data/round-364/read.py table DIR...      seconds
change, processor             4x4  4x4+pool   4x1  2x4+pool   2x4   2x2   4x4
255c7c61  EPYC 7763          3445      3421  4094         -     -     -  3343
255c7c61  Xeon 8573C, turned 2440      2488  3135      2489     -  2595  2501
2a2675bb  EPYC 9V74          1944      2074  3554      1892  1886     -  1894
2a2675bb  Xeon 6975P, turned 1408      1418  2663      1415  1432  1551  1425
efeb09ef  Xeon 6975P         1291      1302  1811      1286  1295  1294  1283
efeb09ef  EPYC 9V74, turned  1585      1585  2187      1575  1565  1592  1572

$ python3 docs/audits/data/round-364/read.py means DIR...      to the job's 4x4
          jobs  time                  host CPU              peak memory           typical memory
4x4+pool     6  1.02 (1.00 to 1.08)   1.00 (0.97 to 1.08)   0.95 (0.88 to 1.06)   0.97 (0.91 to 1.05)
4x1          6  1.50 (1.21 to 1.88)   0.79 (0.76 to 0.81)   0.93 (0.86 to 0.99)   0.89 (0.81 to 0.97)
2x4+pool     5  1.00 (0.99 to 1.01)   0.98 (0.94 to 1.01)   0.96 (0.91 to 1.01)   0.87 (0.81 to 0.96)
2x4          4  1.00 (0.98 to 1.01)   1.00 (0.99 to 1.02)   0.95 (0.91 to 0.98)   0.91 (0.89 to 0.95)
2x2          4  1.04 (1.01 to 1.09)   0.90 (0.83 to 0.94)   0.90 (0.86 to 0.92)   0.86 (0.82 to 0.90)
```

A dash is an arm its job left out to end inside the six hours. `turned` ran the arms in the other order; the table keeps one order of columns.

## The expectation, answered

1. **Wrong. The pool saves no time.** Its six builds took 1.00 to 1.08 times the time without it.
2. **Wrong. It saves no CPU either**: 0.97 to 1.08 times, mean 1.00.
3. **Wrong for one change of three.** `4x1` is 87% slower on 2a2675bb and 40% on efeb09ef, but 24% on 255c7c61, under the 25% said. It is no substitute for the pool, and there is nothing to substitute.
4. **Right.** `2x4+pool` is within 2% of `2x4` in each of the four jobs that built both.
5. **Right.** The peak falls by 0.7 GB at most, and rises by 0.2 GB once. The highest of all is 6.5 GB of 16.
6. **Right, at the edge**: -3.0%, +2.5%, -2.6%, +1.2%, -0.6%, -0.8%.

**Why the model was wrong.** It charged 14% more CPU to four crowded builders, and expected the pool to win that back. The pool did end the crowd: processes queued for a core for 1,418 s instead of about 7,000 (255c7c61, turned), and the most at once fell from 87 to 43.
But waiting in a queue is not lost work. The same compiler run cost 3% more to 6% less CPU with the pool (median of each job), so there was almost nothing to win back.
`4x1` does take 21% less CPU in total. A likely reason is that these four CPUs are two cores with two threads each, and a thread alone on its core works faster. It is no saving for a build: the machine stands idle meanwhile.

## What a 4-core host should use

- **Leave the pool off.** It changes neither time nor CPU, and little memory.
- **2 builders with 4 jobs each are as fast as 4 with 4**, and hold about 9% less memory in the middle of the build. Round 358 found the same.
- **Do not set `--max-jobs 1`.** It cost 21% to 88% of the build time.

Not shown here: hosts of 8 cores and more (`UX-1280`), and a long wide build. In these builds the pool was empty for 0% to 11% of the time, and in round 360's for 84%.

## Agents

no agents launched
