# UX-3782: the report's memory at 2M processes nearly tripled since round 178, and nothing watches it

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-1437`'s closing reading, round 326 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

At 2M processes the `Plane 2 report` row's peak is 648 MB on `2a97919a1` (round 178's merge) and 1,846 MB on main, two runs each on one host. That is above where that round began
(`46463db6`: 1,510 / 1,577 MB). At 248,545 processes, `step.py`, one run each:

```text
tree                       parent VmHWM   largest worker   worker CPU
2a97919a1  2026-11-30        191 MB          108 MB          21.5 s
9d12bd20f  2026-12-06        253 MB          160 MB          25.2 s
5e09bdf53  2026-12-20        274 MB          161 MB          26.9 s
b1491182e  2026-12-24        287 MB          185 MB          37.2 s
e9256cf33  2026-12-26        353 MB          188 MB          37.1 s
```

No one commit did it: each section added state and time per record, and no guard reads either. By the 2M line a project near 10M processes needs about 9 GB for the
report on the build host. That is an estimate, not a reading.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` the shard records, their pickles and the fold's state; `tools/native_trace/` folds
inputs: the audit's log at 248,545 and at 2M; with and without `--jobserver`
track: judgement: which state may be packed or dropped, and where the budget is read

## Required Fix

Name what the added memory holds, give back what no section reads, and put a budget per process on the report's peak and CPU that a change has to meet or move on purpose.

## Out of Scope

`UX-3780`'s per-line calls and `UX-3781`'s second pass.

## Acceptance Test

The parent's peak at 2M processes is at most 1,000 MB with the report unchanged, and a guard on a generated log reddens when a fold keeps one more string per record.
