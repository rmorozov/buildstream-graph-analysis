# UX-3084: one of a hundred short spinners ends with no window

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2283 | **Found by:** CI on PR 496, 2026-12-23 | **Serves:** R4 | **Topic:** guards | **Area:** tools/native_trace | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_process_wall_splits_into_run_queue_and_blocked.py`

## Motivation

`suite (3)` on 7ffbe9ca4 (job 158930090944), 1 of 4,811: the hundred spinners of 6 ms beside four neighbours on two CPUs left 100 END
lines, 99 with the run, queue and span words. The pull request does not touch `hook.c` or the test. One sighting; here 0 of 22 runs
beside other work, and 0 of 8 in the lane's container.

Likely, read and not forced: `take_snap` refuses after its tries when it is preempted between two reads of `/proc/self/schedstat` that
must agree, and the test allows no refusal on a host busier than its own four neighbours.

## Decomposition

surfaces: `take_snap` in `tools/native_trace/hook.c`, the test's count
input classes: no preemption between the reads; one on every try
guards: a refusal is told apart from a word that is wrong or lost

## Required Fix

Force the refusal first. If that is the cause, either the hook's reading survives a preemption or the test bounds how many refusals a
busy host may give, and says so when one is seen.

## Out of Scope

The words' values (`UX-2283`).

## Acceptance Test

With a stall planted between the two reads the cell's verdict names the refusal, and a hook that drops the words for another reason
still reds it.
