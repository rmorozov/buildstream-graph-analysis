# UX-1540: five jobserver tests fail once under host load and pass alone, and no row or ledger names them

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the round-182 close, runs on a 4-core host at load 7-9; the round-184 track runs (`test_every_token_write_is_counted::test_a_full_fifo_is_waited_on_not_spun` failed under load, passed alone; again in the round-184 final push-check, with `test_a_long_ledger_reports_in_bounded_memory::test_a_hold_costs_its_durations_not_its_rows`, both 81 passed alone; the full-FIFO count read two writes on fd 325, another test's, and now counts only its own fd; lane 4's verifier and lane 2: `test_a_held_off_client_reads_back_its_wait.py::test_a_relays_refused_row_keeps_its_wait_running` failed once under load, 3 of 3 alone) | **Serves:** — | **Topic:** guards | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** tests/unit/test_a_held_off_client_reads_back_its_wait.py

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

**Gap measured.** 4-core container, 8 CPU burners (`python3 -c "while True: pass"`) plus another agent's suite; `uptime` 1-min load 9-14 across the runs. Loop: `python3 -m pytest -p no:xdist -q -x <test>`, one process per run.

The five named are three tests (two names are the same function reached by file and by function): narrow-page `big-all-jump`, `test_a_clean_exit_between_snapshot_and_scan_mints_nothing[broker]` (file `test_a_holder_that_released_...`), `test_a_pool_of_one_serializes_the_second_shim_behind_the_first` (file `test_admission_serializes_a_pool_of_one`). Three seen once: the full-FIFO count, the hold peak, the relay's refused row.

| test | runs | red | load (1-min, end of batch) |
|---|---|---|---|
| `test_a_pool_of_one_serializes_the_second_shim_behind_the_first` | 50 | 0 | 7.6, 10.3 |
| `test_a_clean_exit_...mints_nothing[broker]` (whole file, 4 tests) | 50 | 0 | 8.3, 10.0 |
| narrow page `big-all-jump` | 50 | 0 | 14.9, 11.3 |
| `test_a_full_fifo_is_waited_on_not_spun` | 50 | 0 | 8.5, 10.1 |
| `test_a_hold_costs_its_durations_not_its_rows` (file) | 50 | 0 | 11.1, 10.2 |
| `test_a_relays_refused_row_keeps_its_wait_running` | 25 | 1 | 10.6 |

Already fixed before this row: the full-FIFO test counts only its own fd, the hold peak is measured in a fresh interpreter (`ac58dac67`), the narrow page waits on layout settling, `UX-1670` sized pipes from the kernel. Recorded zero for those with the runs above; no edit.

The one red: `assert held <= row["wait_s"] <= held + POLL_S` read `(0.201677581, wait_s 0.201641012)`. `held` is stamped after `ledger.rmdir()` returns; the relay stamps the row before the `open` that finally succeeds, so a test process preempted after the rmdir reads `held` later than the relay's stamp. A test dependence, not the relay's.

**Close measured.** Fix: the floor is the clock read before the rmdir minus `POLL_S`; a wait that restarted at the landing is about 0 s against that 0.15 s floor.

```text
fixed   50 runs, 0 red, load 9.4 at end   (test_a_relays_refused_row_keeps_its_wait_running)
```

**Mutation table.**

| mutation | red | runs, load |
|---|---|---|
| old bound `held <= wait_s` put back (HEAD copy of the file) | the lower-bound assertion, held 0.2002-0.2064 over wait_s by 0.1-4 ms | 9 of 100, load 9.5 |

**Deviations.** Three tests never reddened in 50 loaded runs and are left. The same `held`-after-the-write shape sits in the sibling bounds at `test_a_client_refilled_at_200ms_reads_back_200ms`, the wall-step and 2.15 s tests, and the relay refill test; none reddened here (not run in a loop), so none is edited.

