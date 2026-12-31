# UX-4523: a lab test counts the programs of a try that was refused

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** suite (1) of PR 615 at `bb28b7534`, 2026-12-31 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py`

## Motivation

`test_a_cc1_of_two_seconds_then_as_has_a_start_lag_no_longer_than_its_process_labelled_post_exec` failed, 1 of 4,420 in that shard:

```text
E   AssertionError: assert (['cc1', 'as', 'cc1', 'as'] == ['cc1', 'as']
```

`UX-3726` makes a refused run again, with the same meter. The meter appends to one `records.jsonl`, so the test reads the rows of both tries.

## Decomposition

surfaces: the one test that reads `records.jsonl` after `judged`
inputs: no refused try; one refused try
track: bounded

## Required Fix

The test reads the rows from the last `mark` of its own run on.

## Out of Scope

Why a busy host has a run refused (`UX-2289`).

## Acceptance Test

The first try refused: the test passes. Mutation: all rows are read (red, as on CI).

## Outcome (round 364, 2026-12-31) — 🟢 Done

With `judged` told that the first try was refused, `python3 -m pytest -q -p no:xdist -k a_cc1_of_two` on that file:

```text
all rows, as before     1 failed   ['cc1', 'as', 'cc1', 'as'] == ['cc1', 'as'], CI's own words
rows of the last mark   1 passed
```

The mutation is the first line: the old reading reddens as CI did.
