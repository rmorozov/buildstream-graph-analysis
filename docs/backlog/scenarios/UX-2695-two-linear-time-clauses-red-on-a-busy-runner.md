# UX-2695: two linear-time clauses red on a busy runner

**Priority:** Medium | **Status:** 🟡 In Progress | **Depends on:** — | **Found by:** Ruslan's thread "Speed up our quality gate", 2026-12-22 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_copy_of_identical_lines_replays_in_linear_time.py`, `tests/unit/test_a_newline_free_ledger_run_reads_in_linear_time.py`

## Motivation

Two size-ratio clauses red on code that is linear: `test_a_newline_free_ledger_run_reads_in_linear_time.py` on #453
(6 ms against 53 ms) and `test_a_copy_of_identical_lines_replays_in_linear_time.py` on main `400aa292e` (2 ms against
20 ms). Each takes the best of three wall readings, small first, then large.

## Decomposition

surfaces: `tests/linear.py` (new), the two files
inputs: a loaded runner; quadratic code
gap: three wall readings a few milliseconds long measure the neighbours
track: judgement

## Required Fix

Thread CPU, interleaved, running minima over up to twelve rounds, stopping once the ratio is under the bound.

## Out of Scope

The other ratio clauses, none of them red in the window.

## Acceptance Test

Both green in a loop beside eight burners on four cores; each red on the quadratic it exists for.
