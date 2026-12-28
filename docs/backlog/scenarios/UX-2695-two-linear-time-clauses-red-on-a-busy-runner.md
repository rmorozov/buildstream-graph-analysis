# UX-2695: two linear-time clauses red on a busy runner

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan's thread "Speed up our quality gate", 2026-12-22 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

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

Thread CPU, interleaved, the least of each size over twelve rounds, all of them run.

## Out of Scope

The other ratio clauses, none of them red in the window.

## Acceptance Test

Both green in a loop beside eight burners on four cores; each red on the quadratic it exists for.

## Outcome (round 252, 2026-12-22) — 🟢 Done

**Premise:** held.

### The gap, measured

6 ms against 53 ms (#453) and 2 ms against 20 ms (`400aa292e`), each past the bound of 8 on linear code.

### After

```text
eight burners on four cores, both files in a loop for 55 s: green 7, red 0
```

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| L1 | the replay rescans its taken copies | ratio 16.3 against 8 |
| L2 | a run past the cap is carried | ratio 51.5 against 8 |
| A1 | the ratio stops at the first round under the bound | `test_a_ratio_reads_every_round.py` |

### Deviation from the Required Fix

The first version stopped once the ratio was under the bound. The advisor measured what that passes beside load: a true
ratio of 10 in 6 of 25 readings, against 0 of 25 with every round read. It now reads every round.
