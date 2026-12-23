# UX-2612: a second scheduler run in one bst process never starts a build under the patch

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 248's seed search (seed 3471, `scheduler`), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_second_scheduler_run_starts_its_builds.py

## Motivation

A token that comes home in the asyncio iteration whose harvest stopped the loop makes `TokenResources._woken` call bst's
`_sched()`. Its `_sched_handle` is then a callback of a closed loop, and bst 2.8.2's `Scheduler.run` never clears it, so
the next run queues nothing and waits forever. On main `25f6d2875`, `/mnt/project-files/admission-removal-round-248/`:

| `stale_sched_handle.py` | run 2 |
|---|---|
| as is | never ends, 0 of 3 started |
| `--control` (handle cleared between runs) | ends, 3 of 3 |

Low, from reading bst 2.8.2's `_stream.py`: the runs before a build's (junction fetch, cache query) hold no token, and
`bst build` runs nothing after it. No bst command was seen to hang.

## Decomposition

surfaces: `_woken` in `tools/jobserver/bst_scheduler.py`, `MiniBst` in `tests/jobserver_harness.py`
inputs: a token home before, in and after the last harvest; one run, two runs
gap: the wake asks nothing about a loop that is stopping
track: judgement

## Required Fix

A run that ended leaves nothing of the patch's queued for the next one.

## Decision

```text
Route:     `_woken` returns when no build runs, as `_looked` does. The last job's completion queued the harvest that takes
             whatever is ready on bst's own slot, so nothing waits for that wake.
Rejected:  - Clear `_sched_handle` at the run's end: bst's field, on a path the patch does not wrap.
Files:     tools/jobserver/bst_scheduler.py
Size:      2 added, tests aside
Guard:     tests/unit/test_a_second_scheduler_run_starts_its_builds.py
Mutation:  the wake queues on a stopping loop again
Class:     product
Invariant: a ready build with none running is started by bst's own slot, never by a token
Proof:     is anyone waiting for this wake: with none running `reserve` takes the slot and never refuses, so no reader is
             armed for that state, and one armed before is stale.
Residual:  none
Split:     with UX-2760, the same function
```

## Out of Scope

A second run started by a client of bst's Python API.

## Acceptance Test

Two runs in one process, the token home in the first one's last iteration: the second starts 3 of 3. Mutation: the wake
queues on a stopping loop again (red).

## Attacks

Breaker design pass with `UX-2760`'s, `def11b71a`: none. Two runs start 3 and 3 (main 3 and 0, `two_runs.py`); in 10,000 walks no
ready build that fits sat with none running, another queue's jobs holding slots included.

## Outcome (round 270, 2026-12-23) — 🟢 Done

**Premise:** held. `python3 /mnt/project-files/admission-removal-round-248/stale_sched_handle.py` from the checkout's root:

```text
main cdebc236c    run 2 ended: False | started 0 of 3
this commit       run 2 ended: True  | started 3 of 3
```

| mutation | reddened |
|---|---|
| the wake queues on a stopping loop again | the token home in the last iteration (`[in]`); before and after it are controls |

**Deviation:** none.
