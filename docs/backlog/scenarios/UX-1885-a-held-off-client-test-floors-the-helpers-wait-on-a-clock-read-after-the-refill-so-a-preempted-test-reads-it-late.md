# UX-1885: a held-off client test floors the helper's wait on a clock read after the refill, so a preempted test reads it late

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1540` | **Found by:** the steward on #395's CI, bst-tests (ubuntu-26.04) job 145793801653, a diff that does not touch the file | **Serves:** — | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_held_off_client_reads_back_its_wait.py::test_a_reader_preempted_after_the_refill_still_reads_a_floor_under_the_wait`

## Motivation

`_held_off` writes the refill, then reads the clock as `held`; four tests assert `held <= wait_s`. The helper stamps
its wait as the write lands, so a test descheduled between its write and its clock read reads past the stamp:

```text
tests/unit/test_a_held_off_client_reads_back_its_wait.py::test_a_wall_clock_step_is_not_a_wait   # job 145793801653
assert 0.2025164390000782 <= 0.202126722
```

`UX-1540` fixed the same shape in the relay's refused-row test and left these four.

## Decomposition

surfaces: `tests/unit/test_a_held_off_client_reads_back_its_wait.py` (`_held_off` and its four callers)
guards: a schedule with the reader descheduled after the write
gap: the lower bound is read after the event it bounds
track: bounded

## Required Fix

Read the clock before the write as the floor (`written`), keep the read after it as the ceiling (`held`).

## Out of Scope

The helpers' own stamping (`token.c`).

## Acceptance Test

A reader descheduled `POLL_S / 2` after the write still passes; flooring on `held` again reds it every run.

## Outcome (round 205 follow-up, 2026-12-05) — 🟢 Done

**Premise:** held. The race is narrow: under 8 CPU burners here neither floor reddened (`loadloop.sh`, 60 runs of the
three run/relay tests each, load 8.6), so a load loop cannot witness it; a deterministic deschedule does.

### After

`_held_off` returns `(written, held)`, read before and after the write; each caller asserts
`REFILL_S <= written <= wait_s <= held + POLL_S`. A `preempted` sleep between the write and the second read stands in
for the descheduled test.

```text
$ python -m pytest -q -p no:xdist tests/unit/test_a_held_off_client_reads_back_its_wait.py
27 passed in 10.64s
```

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| 1 | floor on `held` again (both assertion shapes) | `test_a_reader_preempted_after_the_refill_still_reads_a_floor_under_the_wait`, 3 of 3 runs |
| 2 | no deschedule (`time.sleep(preempted)` dropped) | the same guard, on its "never landed" check |
| 3 | the guard's landed check back to `held > wait_s`, with Codex's 35 ms lag before `seen` | the guard, 3 of 3 (the new one: 3 of 3 green) |

**Review (Codex P2 on #396):** the guard's landed check, `held > wait_s`, read a lag before `seen` as no deschedule.
The deschedule now starts once the helper's `acquire` row is in the ledger, and the check reads `held - written`.

A second P2: a reader descheduled between an empty ledger read and `proc.poll()` saw the helper gone with its row
written; the loop now polls first and reads the ledger after (Codex's 35 ms gap: old red 3 of 3, new green 3 of 3).
