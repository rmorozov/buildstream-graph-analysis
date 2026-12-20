# UX-2336: a second unwind signal after the lab restores its handlers kills it by the default action

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** merge steward, 2026-12-20: `test_a_fault_at_each_boundary_leaves_nothing_the_lab_started[procs_listed-Real-time62]` redded #434's test (3.12) on 6af51cdb2 (CI run 50605469487), and failed 3 of 24 alone on main e8ab802e5 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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
