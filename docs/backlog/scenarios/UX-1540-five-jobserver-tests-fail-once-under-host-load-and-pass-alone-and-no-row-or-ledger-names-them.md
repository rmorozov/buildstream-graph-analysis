# UX-1540: five jobserver tests fail once under host load and pass alone, and no row or ledger names them

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-182 close, runs on a 4-core host at load 7-9; the round-184 track runs (`test_every_token_write_is_counted::test_a_full_fifo_is_waited_on_not_spun` failed under load, passed alone; again in the round-184 final push-check, with `test_a_long_ledger_reports_in_bounded_memory::test_a_hold_costs_its_durations_not_its_rows`, both 81 passed alone; the full-FIFO count read two writes on fd 325, another test's, and now counts only its own fd; round 188's verifier and lane 2: `test_a_held_off_client_reads_back_its_wait.py::test_a_relays_refused_row_keeps_its_wait_running` failed once under load, 3 of 3 alone) | **Serves:** — | **Topic:** guards | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — open; the reproduction under load is the guard, named when reproduced

## Motivation

On a 4-core host at load 7-9, these five tests each failed once and passed when run alone:

- `test_the_narrow_page_keeps_its_place.py::...[big-all-jump]`
- `test_a_holder_that_released_before_the_audit_looked_is_not_refunded.py::...[broker]`
- `test_a_pool_of_one_serializes_the_second_shim_behind_the_first`
- `test_a_clean_exit_between_snapshot_and_scan_mints_nothing[broker]`
- `test_admission_serializes_a_pool_of_one`

`tests/flake_ledger.json` is not the place for them. Its entries are appended by `tools/dev_tier_drift.py --adopt-flake` from a CI gate's `--against` run, with a `run_id` and a measured `shift`. These failures have no CI run and no shift, so a hand-written entry would be a figure nobody measured.

Class: process.

## Decomposition

surfaces: the five tests named above
guards: each passes under load 7-9 on the same host, measured with the load pasted
gap: no test names the load it needs, so a loaded run reads as a regression
track: bounded; read each failing assertion under load, then fix the timing dependence or name the load

## Required Fix

Reproduce each of the five under load 7-9 with `-n 1`, and read the failing assertion. Fix the timing dependence in each, or name the load it needs in the test. Do not hand-edit `tests/flake_ledger.json`; CI appends it.

## Out of Scope

The tier-drift gate and its ledger. Tests outside the five.

## Acceptance Test

Each of the five passes under load 7-9 across the measured runs, with the load and the run count pasted. Mutation: put back the timing bound that failed (red under load).

## Outcome
