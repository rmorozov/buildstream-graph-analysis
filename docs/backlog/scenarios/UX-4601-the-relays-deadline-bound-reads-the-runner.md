# UX-4601: the relay's deadline bound reads the runner

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** run 52850520397 of PR 614, job 163606889209, 2026-12-30 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py`

## Motivation

A relay that never answers holds make for `ANSWER_MS`, 1 s. The test allows its first job 1.1 s from make's parse, and that span also holds the gate's start, the relay's spawn and the job's own shell:

```text
held-4.4.1: the first job started 1.114 s after the parse (bound 1.1)
```

## Decomposition

surfaces: `tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py`
inputs: `held` and `late r`, whose relay outlives the deadline; make 4.2.1, 4.3 and 4.4.1; a load through the run, and one that falls on part of it
gap: 0.1 s has to cover what the start costs on that runner
track: bounded

## Required Fix

The start is judged by one beside it whose relay exits at once: the same path without the wait. The difference may be `ANSWER_MS` and 0.1 s. A pair over that is read again, twice at most. Load only adds, and it can fall on one of the two; a gate that waits too long does so in every pair.

## Out of Scope

The cells whose relay exits. Their bound is 0.5 s, and they read 0.05 s under load.

## Acceptance Test

Green with 0.2 s added to one start or to every start. Red with a gate that waits 120 ms past its deadline.

## Outcome

Seconds from the parse to the first job, the three makes:

```text
                       held, late r      /bin/false, the control
idle                   1.005 to 1.006    0.005 to 0.007
24 busy loops, 4 CPUs  1.024 to 1.047    0.044 to 0.052
```

The control carries the load's cost. With 0.2 s added to the first start alone, and with it added to every start, the `held` cells pass: 6 of 6.

| mutation | reddened |
|---|---|
| the gate waits 200 ms past its deadline | `held` on the clock, `(1.207, 0.006)` three times; `late r` on its peak of 4 |
| the gate waits 120 ms past it | `held` and `late r` on the clock, 1.126 to 1.127 s against 0.006 to 0.007 s, three times each |

**Not covered:** a gate that waits too long only now and then passes on a later pair. **Not reproduced:** CI's own 1.114 s; 24 busy loops reached 1.047 s here.
