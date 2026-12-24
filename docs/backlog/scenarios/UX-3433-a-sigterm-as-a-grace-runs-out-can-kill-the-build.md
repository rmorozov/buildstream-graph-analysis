# UX-3433: an outer capture's SIGTERM, a moment before the inner one notes its own lapse, kills the build

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** CI's suite (4) on PR 528, `test_a_grace_that_runs_out_in_two_stops_is_no_second_ctrl_c[two]`, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py`

## Motivation

Two captures' graces run out together, and the outer one sends SIGTERM. `Owner._on` takes it for the lapse's within 1 s after `lapsed_at`. One that lands
after the wait has returned and before `by_itself` sets `lapsed_at` is a counted press, the SIGTERM step ends at once, and `bst` is killed as it stops:

```text
the build did not stop within 2s of SIGINT - sending SIGTERM. ...
the build did not stop after SIGTERM - sending SIGKILL          (at once, not after TERM_WAIT_S = 30)
AssertionError: '' == 'stopped'
```

## Decomposition

surfaces: `_Stop.by_itself` in `tools/bst_run_wrapped.py`
inputs: a SIGTERM in that gap, with the grace run out and with the wait cut short
journey: press Ctrl-C once on a capture inside a capture, and keep `bst`'s summary
gap: the handler learns of the lapse after the fact
track: mechanical

## Required Fix

A press that came before `lapsed_at` was set, in a stop whose grace ran out, is part of that lapse.

## Out of Scope

An outer SIGTERM more than `PAIR_S` late, as from a capture the host kept off the CPU for a second.

## Acceptance Test

A SIGTERM right after the wait returns leaves the SIGTERM step its full time when the grace ran out, and counts when the wait was cut short.
