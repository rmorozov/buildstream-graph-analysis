# UX-3382: a lab cell asks for a start lag under 500 ms, and a loaded runner took 539

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** CI on #520, suite 4, 2026-12-24 | **Serves:** R4 | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py`

**Flake:** tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py

## Motivation

`test_a_cc1_of_two_seconds_then_as_has_a_start_lag_of_milliseconds_labelled_post_exec` ends in `lag["value"] < 500`, a wall time beside three
other test workers. Job 159384575623, on a diff that touches no lab file:

```text
{'value': 539.276469, 'bound': 20000.0, 'verdict': 'pass', 'label': 'post-exec; spawn queue unmeasured'}
```

The lab's own bound passed the run; the test's own figure did not.

## Required Fix

The cell holds that the lag is measured from the exec and labelled so, by something a loaded host does not move.

## Out of Scope

The lab's 20 s bound.

## Acceptance Test

The cell passes 10 times beside 12 busy processes, and a lag counted from the charge's end reddens it.
