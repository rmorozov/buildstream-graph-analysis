# UX-2336: a second unwind signal after the lab restores its handlers kills it by the default action

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** merge steward, 2026-12-20: `test_a_fault_at_each_boundary_leaves_nothing_the_lab_started[procs_listed-Real-time62]` redded #434's test (3.12) on 6af51cdb2 (CI run 50605469487), and failed 3 of 24 alone on main e8ab802e5 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_repeat_unwind_signal_never_kills_the_lab.py

## Motivation

The cell sends signal 62 three times, 0.1 s apart, once the lab reaches `procs_listed`. It expects exit 190 and read
`AssertionError: (-62, '')`: the lab died of the signal itself, with nothing on stderr. `Lab.execute` restores the saved
dispositions in its `finally` while `SystemExit(190)` is still unwinding, so `SIG_DFL` is back for 62. Signals two
and three can land after that restore and before the interpreter exits, and the default action kills the process.
That is the likely mechanism. It is not yet measured: the cell's `count` is 3 and `procs_listed` tears down fast.

## Decomposition

surfaces: `tools/vcpu/lab.py` (`execute`'s `finally`, `restore_handlers`), `tools/vcpu/costs.py` (the same restore)
input classes: one signal; a repeat landing during teardown; a repeat landing after the restore, during exit
guards: a lab already unwinding on signal n exits 128 + n whatever repeats arrive, at every step in `STEPS`
gap: the restore re-arms the default action before the exit it is unwinding toward

## Required Fix

Decide: leave the unwind handler installed (or `SIG_IGN` the unwind set) while a `SystemExit` from `_unwind` is
propagating, and restore only on a normal return; or restore and re-raise so the exit status is the signal's
`128 + n` either way. Check it against UX-2287, which shares `_signals_held` but is a different escape.

## Out of Scope

UX-2287's restore-loop back-edge.

## Acceptance Test

A stand-in lab receiving signal n, then n again after `restore_handlers`, exits 128 + n, 200 of 200 times. The
`procs_listed-Real-time62` cell passes 100 of 100 alone. Restoring the handler before the exit reddens the guard.

## Outcome (round 236, 2026-12-20) — 🟢 Done

**Premise:** held, one level further than filed. `drive` installs the handlers before `execute`, so `execute`'s
restore is a no-op on the cell's path; the kill is the interpreter's exit, which resets every Python handler to
`SIG_DFL` (`_PySignal_Fini`), so a repeat landing after that takes the default action.

### The gap, measured

```text
$ git stash push tools/vcpu/lab.py
$ pytest -q -p no:xdist tests/unit/test_a_repeat_unwind_signal_never_kills_the_lab.py -k during_exit
AssertionError: ({-15}, ...)  ({-1}, ...)  ({-62}, ...)  ({-3}, ...)   # 5 of 5 runs per signal
```

A sender repeating n at a lab already unwinding on n kills it 5 of 5 times per signal, `SIGRTMIN+28` included;
the merge steward read the real cell red 3 of 24 alone on main e8ab802e5.

### After

```text
$ pytest -q -n 4 tests/unit/test_a_repeat_unwind_signal_never_kills_the_lab.py      # three runs
9 passed · 9 passed · 9 passed
$ for i in $(seq 100); do pytest -q -p no:xdist "...::test_a_fault_at_each_boundary_leaves_nothing_the_lab_started[procs_listed-Real-time62]"; done
post-fix: 100 passed, 0 failed of 100
```

`_unwind` sets each signal it owns to `SIG_IGN` as it raises `SystemExit(128 + n)`, and `restore_handlers` leaves
those alone; `unwound()` hands an in-process caller its defaults back, and `install_handlers` calls it first.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | the fix out (`_unwind` raises with the handler kept, restore puts `SIG_DFL` back) | 9 of 9 |
| A2 | `restore_handlers` restores a signal `_unwind` ignored | 5 of 9 (after_restore x4, in-process) |

### Deviation from the Required Fix

`SIG_IGN` rather than keeping the handler: a Python handler cannot survive interpreter exit. Checked against
UX-2287: different escape (the restore loop's back-edge), left open.
