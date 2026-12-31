# Round 370 - what the job pool saves on real builds with eight cores

Run on 2026-12-31 on `claude/project-thread-9eqppv`, base main `67326a4c1`. It asks round 364's question again, on a larger machine.

```text
filed         UX-4524 (Medium), open until the builds are read
closed        none
unused        UX-4525 to UX-4539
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

## Agents

no agents launched
