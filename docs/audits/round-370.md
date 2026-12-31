# Round 370 - what the job pool saves on real builds with eight cores

Run on 2026-12-31 on `claude/project-thread-9eqppv`, base main `67326a4c1`. It asks round 364's question again, on a larger machine.

```text
filed         UX-4524, UX-4525 (Medium), and UX-4526 (Medium) after the merge
closed        UX-4524
unused        UX-4527 to UX-4539
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## Expected before the builds ran

Written and pushed before the first of these builds started. The host is a Ryzen 9950X that gives a job 8 of its CPUs, no two on one core. Arms are in [`UX-4524`](../backlog/scenarios/UX-4524-what-the-pool-saves-on-real-builds-with-eight-cores-is-unread.md).

Round 364's small model, with 8 cores and no charge for crowding, on round 358's one-builder captures. An element's wide part is taken to go twice as fast with 8 jobs as with 4, which is the most it can.

| change | `4x8` | `4x4` | `2x8` |
|---|---|---|---|
| 255c7c61 | 1 | 1.27 | 1.28 |
| 2a2675bb | 1 | 1.46 | 0.98 |
| efeb09ef | 1 | 1.33 | 1.07 |

1. **`4x8+pool` saves nothing**: 0% to 4% slower than `4x8` in each change.
2. **`4x4+pool` is 5% to 20% faster than `4x4`** in each change, as the pool lends an element more than its 4 jobs when others are idle.
3. **`4x4` is 10% to 40% slower than `4x8`** in each change.
4. **`4x4+pool` is within 5% of `4x8`.** The pool gives back what a low `max-jobs` takes, and no more.
5. **`2x8` is not faster than `4x8`** in any change, by more than 2%, and the pool changes it by under 4%.
6. The first and the last `4x8` of a job are within 2%.

What would change the advice: if 1 fails with a gain, the pool is worth it wherever there are 8 cores. If 2 fails, it is worth nothing on these builds at all.

## What the builds took

Runs 52927288822 and 52940943400 of `bst-perf-tools/bga-bench`, three jobs, 15 builds, every one with exit 0. A job stopped at 73 minutes, so six arms were left out.

```text
$ python3 docs/audits/data/round-364/read.py table DIR...      seconds
change      4x8  4x8+pool   4x4  4x4+pool  2x8+pool   2x8   4x8
255c7c61    940       901   922         -         -     -   947
2a2675bb    662       667   773       665         -     -   662
efeb09ef    654       618   648       618       625     -   656

to the mean of the job's two 4x8       time   host CPU   peak memory
255c7c61  4x8+pool                     0.95   0.95       0.86
2a2675bb  4x8+pool                     1.01   1.01       1.08
efeb09ef  4x8+pool                     0.94   0.93       0.97
255c7c61  4x4                          0.98   0.93       1.01
2a2675bb  4x4                          1.17   0.93       0.94
efeb09ef  4x4                          0.99   0.91       0.93
2a2675bb  4x4+pool                     1.00   1.00       0.98
efeb09ef  4x4+pool                     0.94   0.93       0.82
efeb09ef  2x8+pool                     0.95   0.93       0.88
```

A dash is an arm that was left out. One build an arm, except `4x8`.

## The expectation, answered

1. **Wrong for two changes of three.** `4x8+pool` is 5% and 6% faster, and 1% slower on 2a2675bb.
2. **Right for one, short for the other.** `4x4+pool` is 14% faster than `4x4` on 2a2675bb and 4.6% on efeb09ef, where 5% was the least said. 255c7c61 did not build it.
3. **Wrong for two of three.** `4x4` is 17% slower on 2a2675bb, and 2% and 1% faster on the others.
4. **Right for one of the two that built it.** `4x4+pool` is 0.5% off `4x8` on 2a2675bb and 6% faster on efeb09ef: it gives back more than a low `max-jobs` takes.
5. **Not answered.** No job had time for `2x8`. `2x8+pool` was built once, 1% slower than `4x4+pool`.
6. **Right**: +0.8%, 0.0%, +0.3%.

**Why the model was wrong.** It charged nothing for crowding, because on 4 cores there was nothing to charge. Here there is: the same compiler run takes 8%, 2% and 12% less CPU with the pool than in `4x8` (median of 710, 564 and 374 compiles over 0.3 s of CPU), and the last `4x8` is within 1.2% of the first.

```text
$ python3 docs/audits/data/round-364/read.py compiles DIR...      the three jobs' logs, unpacked
255c7c61: 711 compiles over 0.3 s of CPU in 1-4x8
  2-4x8+pool  n= 710  median 0.920  sum 0.911
  3-4x4       n= 240  median 0.937  sum 0.943
  7-4x8       n= 710  median 0.999  sum 0.997
2a2675bb: 564 compiles over 0.3 s of CPU in 1-4x8
  2-4x8+pool  n= 564  median 0.979  sum 0.965
  3-4x4       n= 217  median 0.949  sum 0.943
  4-4x4+pool  n= 217  median 0.959  sum 0.934
  7-4x8       n= 564  median 1.000  sum 0.997
efeb09ef: 374 compiles over 0.3 s of CPU in 1-4x8
  2-4x8+pool  n= 374  median 0.880  sum 0.869
  3-4x4       n=  60  median 0.952  sum 0.945
  4-4x4+pool  n=  60  median 0.948  sum 0.935
  5-2x8+pool  n= 374  median 0.903  sum 0.896
  7-4x8       n= 374  median 0.988  sum 0.977
```

A compile is matched by its tool, element and command line, where that ran once in both arms. Meson elements compile with `-flto=<max-jobs>`, so an arm with 4 jobs matches fewer.

Four builders with eight jobs start up to 32 processes on 8 CPUs. The pool cut the wait for a CPU from 2,390 s to 558 s on 255c7c61. That the lost CPU goes to shared caches is a guess; no counter was read.
2a2675bb gains nothing: it was the least crowded of the three, with a wait of 804 s.

**The CPUs.** Each guest CPU says it has a core of its own, and its cache map puts CPUs 8 and 9, 10 and 11 and so on behind one L2, as two threads of one core would be. A spin test of 2026-12-04 saw no CPU slow another. A guest's map need not be the host's, so "8 usable CPUs" is all that is claimed here, in place of the "no two on one core" above.

## What an 8-core host should use

- **Turn the pool on** for a build of many elements: 6% less time at best, 1% more at worst.
- **With the pool, 4 or 8 for `max-jobs` is the same.** Without it 4 jobs cost 17% once and won 1% to 2% twice.
- `bga analyze` says the opposite: it calls 8 cores a small host and proposes `--jobserver off` for all three. Filed as `UX-4525`.

Not shown here: 16 cores (`UX-1280`), `2x8` without the pool, and any repeat of a pool arm.

Paid: 234 minutes, $14.98. 33 of them built nothing: three starts ended at a slow download, of the base twice and of one change's sources once.

## Agents

no agents launched
