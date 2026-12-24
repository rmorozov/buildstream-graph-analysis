# UX-2965: a signal after the status is decided replaces it

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the storm's seed 3 in #496's push-check, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Low:** `tools/capture_owner.py` · ordering

**Guard:** `tests/unit/test_one_owner_takes_every_signal_of_a_capture.py`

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

## Decision

```text
Route:     `leave` of a process entry whose first signal set the status goes from its handlers to one that does nothing for 1 s and
           then gives the caller's back, with the three blocked in between.
Rejected:  The signals blocked, or ignored, until the exit: a child of an embedding program would inherit that, and its next entry
           would find itself deaf.
Files:     tools/capture_owner.py
Size:      4
Guard:     test_one_owner_takes_every_signal_of_a_capture.py
Mutation:  the handlers given back; the signals ignored
Class:     product (R4)
Invariant: Once a first signal is taken, a process entry exits 128 + that signal.
Proof:     "is the status decided": `first`, written only by the handler and read with the three blocked.
```

## Attacks

Round 285's breaker on the design and its prototype; the answer is in the code.

| input | on the prototype | answer |
|---|---|---|
| a program that catches the interrupt and enters again | every later entry deaf, as if started with the three ignored | a handler that does nothing, which the next entry may replace |
| pass 2: the same program, no further entry | INT, TERM and HUP do nothing for good | the caller's handler is back after 1 s |
| the verifier: that program gets one signal within the second | lost | accepted: signals under 1 s apart are one press everywhere in bga (`PAIR_S`) |

## Required Fix

A process entry whose first signal decided the status goes straight from its handlers to ignoring the three.

## Out of Scope

A signal that comes once a capture with no signal is over: its default action is right. A library's call, which gives every handler back.

## Acceptance Test

Each pair above exits 128 + the first signal. A mutation that gives the handlers back reddens it, and a library's call still finds its own
handlers after a signal (container).

## Outcome (round 285, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

`owned(main)`, the first signal inside `main`, the second as `leave` returned, 5 runs each:

```text
signals   main   here
15        143    143
15, 2     -2     143
15, 1     -1     143
2, 15     -15    130
1, 2      -2     129
```

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| the handlers given back; at once | `test_a_signal_after_the_owner_left_does_not_replace_the_first` |
| nothing done for good | `test_a_program_that_goes_on_after_an_interrupted_entry_hears_its_signals` |
| the three ignored from there on | `test_a_program_that_goes_on_after_an_interrupted_entry_can_enter_again` |

**Deviation:** a handler that does nothing, not the ignored signals of the Required Fix: a program that catches the interrupt and goes on would stay deaf.
