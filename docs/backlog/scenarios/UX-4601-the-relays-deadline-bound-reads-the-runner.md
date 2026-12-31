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

`docs/audits/data/round-369/relay_starts.sh` runs a copy of the test that prints each start: seconds from make's parse to its first job, for make 4.2.1, 4.3 and 4.4.1. Its argument is a number of `while :; do :; done` shells beside it:

```text
$ bash docs/audits/data/round-369/relay_starts.sh 0       9 passed
/bin/false 0.006 0.005 0.006    held 1.006 1.006 1.006    late r 1.005 1.005 1.006
$ bash docs/audits/data/round-369/relay_starts.sh 24      9 passed
/bin/false 0.064 0.037 0.044    held 1.037 1.014 1.036    late r 1.045 1.044 1.028
```

`/bin/false` is the control, and it carries the load's cost. With 0.2 s added to a start by the script, all pass where a bound of 1.1 s would not:

```text
$ bash docs/audits/data/round-369/relay_starts.sh first   # the first start alone: a second pair is read
3 passed    held 1.207 1.207 1.207
$ bash docs/audits/data/round-369/relay_starts.sh every   # each start, the control's too
3 passed    held 1.206 1.206 1.206
```

The mutations are `docs/audits/data/round-369/mutations.sh`, which makes each in a worktree of `HEAD` and runs its test. Here on make 4.4.1, `held` and `late r`:

```text
$ bash docs/audits/data/round-369/mutations.sh
== the gate waits 200 ms past its deadline
E   AssertionError: late r: rc 0, 12 jobs, peak 4
E   Failed: the first job started over 1.1 s later than with no wait, (s, control s): [(1.205, 0.005), (1.206, 0.005), (1.206, 0.005)]
2 failed
== the gate waits 120 ms past its deadline
E   Failed: the first job started over 1.1 s later than with no wait, (s, control s): [(1.126, 0.005), (1.126, 0.005), (1.126, 0.006)]
E   Failed: the first job started over 1.1 s later than with no wait, (s, control s): [(1.126, 0.005), (1.126, 0.005), (1.126, 0.006)]
2 failed
```

**Not covered:** a gate that waits too long only now and then passes on a later pair. **Not reproduced:** CI's own 1.114 s.

**Outside review** of `32e806908`, one finding, fixed: these readings named no command. The scripts are kept now, and the figures are their runs, on 4 processors.
