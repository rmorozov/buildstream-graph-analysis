# UX-2965: a signal after the status is decided replaces it

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the storm's seed 3 in #496's push-check, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/capture_owner.py` · ordering

**Guard:** none — open; `tests/unit/test_one_owner_takes_every_signal_of_a_capture.py` is where it goes

## Motivation

`Owner.leave` gives the default handlers back, and only the exit hook `_settled` ignores the signals again. One that comes between the two
ends the process by itself, whatever status was decided. `owned(main)` with the first signal inside `main` and the second as it returned:

```text
signals 15    status 143
signals 15,2  status -2
signals 15,1  status -1
signals 2,15  status -15
signals 1,2   status -2
```

A shell that runs a script stops the script for a child that SIGINT ended, and goes on after a 143. The storm's seed 3 sends SIGTERM, SIGHUP
0.2 s later and SIGINT 1.1 s after that: on a loaded host the last one met the gap, 1 in 720 runs with the times shifted, and once in a
push-check. `UX-1931`'s attack 11 named it, with the answer below; what shipped narrowed it to the end of `leave`.

## Decomposition

surfaces: `Owner.leave`, `entry` and `_settled` in `tools/capture_owner.py`
inputs: a process entry with a first signal, one with none, a library's call, a program that embeds the entry and runs children after it
gap: the handlers are given back though the status is decided

## Required Fix

A process entry whose first signal decided the status goes straight from its handlers to ignoring the three.

## Out of Scope

A signal that comes once a capture with no signal is over: its default action is right. A library's call, which gives every handler back.

## Acceptance Test

Each pair above exits 128 + the first signal. A mutation that gives the handlers back reddens it, and a library's call still finds its own
handlers after a signal (container).
