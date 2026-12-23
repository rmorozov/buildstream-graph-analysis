# UX-2612: a second scheduler run in one bst process never starts a build under the patch

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 248's seed search (seed 3471, `scheduler`), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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

## Out of Scope

A second run started by a client of bst's Python API.

## Acceptance Test

Two runs in one process, the token home in the first one's last iteration: the second starts 3 of 3. Mutation: the wake
queues on a stopping loop again (red).
