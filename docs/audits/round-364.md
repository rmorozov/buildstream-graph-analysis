# Round 364 - what the job pool saves on a small host

Run on 2026-12-30 on `claude/project-thread-9eqppv`, base main `f3c564b37`. The first lane of the batch the owner chose that night.

```text
filed         UX-4520 (High), open until the builds are read
closed        UX-4521, UX-4522 (Medium)
unused        UX-4523 to UX-4539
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

## Agents

no agents launched
