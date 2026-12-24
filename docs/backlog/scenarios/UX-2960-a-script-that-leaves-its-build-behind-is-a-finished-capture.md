# UX-2960: a script that ends before its `bst build &` is a finished capture

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 269, on `UX-2683`'s healthy cells, 2026-12-23, pre-existing | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py`

## Motivation

`bga capture run -- s.sh`, where `s.sh` runs `bst build all.bst &` and ends 4 s later: the capture exits 0 at once with a report of
what had run, and nothing says that the build goes on. On BuildStream 2.8.2 that build then ends 0, its later elements in no
report (`leftbg.py`).

## Decomposition

surfaces: `run_wrapper_command`, `_Recorder` in `tools/bst_run_wrapped.py`
inputs: a script that ends while its build loads, builds, or prints its summary
gap: `_Recorder` knows that the shim lives and its build is not over, and the capture does not say it

## Decision

```text
Route:     When the script has ended and the shim still holds its lock, the capture says so on stderr and waits until the shim's
           byte says "ended" or "over", or its lock is free, then names the status the build ended with. A signal raises in the wait,
           and the stop follows. The exit stays the script's.
Rejected:  Exit non-zero at once with the build left running: the report the user asked for would still lack the build.
           The build's own status as the exit: a script that ends without `wait` has said that it does not ask.
Files:     tools/bst_run_wrapped.py docs/guides/cli.md
Size:      35
Guard:     test_a_build_run_through_a_wrapper_script_is_captured.py
Mutation:  no wait; a wait that ignores the free lock; one past the build's end; no wait for its last lines; status or lock unsaid
Class:     product (R1)
Invariant: A capture that exits by itself has the end of the build it records in its log, or has said why not.
Proof:     "does the build run": the lock its shim holds and the byte it writes (`UX-2683`). A lock that was refused says nothing:
           then the capture ends as before, and says so if a recorded build is alive.
```

## Attacks

Round 285's breaker on the design and its prototype; the answer is in the code.

| input | on the prototype | answer |
|---|---|---|
| the build is over and a job keeps its output open (300 s) | waited for that job | the wait is only while the byte says "holds"; 1 s for its last lines |
| the shim stopped by someone | waited for until a Ctrl-C | accepted: the capture says what it waits for |
| pass 2: a job of the ended build that prints every 0.05 s | waited for as long as it prints | the end is asked for by the clock, not in a pause |
| pass 2: `bst shell &` left, no `bst build` run | "a lock was refused" | said only of a `bst` with the recording shim's mark |
| pass 2: the build ends within 1 s of its script, or its shim by a signal | its status unsaid, or "unknown" | said whenever the script left it; "ended" carries it too |
| pass 2: stderr full and unread | the line blocks the capture | left (Low): any line of bga does, on main too |
| the verifier: the script ends after its shim started and before that holds the lock | waited for, its status unsaid | said whenever the capture waited |

An advisor the owner asked for (a second model, given the three options and no recommendation) chose the wait too, and asked for two lines
the design lacked: the build's status, since the exit is the script's, and a word where the lock was refused. Both are in the Route.

## Required Fix

The capture waits for the build it records, or says that it left it running and exits non-zero.

## Out of Scope

A second `bst build` of the script, which is not recorded.

## Acceptance Test

A script that ends 1 s into a 4 s fake build in its background: the log has `Return code:`, or the exit is not 0 and stderr names the
build. A mutation that drops the check reddens it (container).

## Outcome (round 285, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

Real BuildStream 2.8.2; `bst ... build all.bst &`, then `sleep 3; exit N`:

```text
                       main                                              here
exit 0                 exit 0 at 2.7 s, 17 processes and 3 mounts left   exit 0 at 50.1 s, nothing left, the log whole
exit 3                 exit 3, the same left                             exit 3 at 50.1 s, nothing left
a Ctrl-C in the wait   -                                                 exit 130 in 0.5 s, nothing left
its shim killed        -                                                 exit 1 in 3.8 s, nothing left (`UX-2683`)
```

stderr: `bga: the script has ended and its `bst build` still runs: waiting for it; interrupt to stop it.`, then `bga: the `bst build` that
the script left running has ended with exit status N.` Where the shim's lock was refused: that it cannot wait, and that the report is cut short.

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| no wait | `test_a_build_the_script_leaves_is_waited_for` |
| waited past the build's end; the end asked for only in a pause | `test_a_job_that_keeps_a_left_builds_output_is_not_waited_for` |
| its last lines not waited for | `test_a_left_builds_closing_lines_are_waited_for` |
| the free lock not seen | `test_the_wait_for_a_left_build_ends` |
| the status unsaid; a signal's number without its sign | `test_the_status_of_a_left_build_is_named` |
| the status unsaid of one that took its lock late | `test_a_build_whose_shim_is_about_to_take_its_lock_is_named_too` |
| a refused lock unsaid, or said of a `bst` that is no build | `test_a_left_build_that_cannot_be_waited_for_is_named` |

**Deviation:** both halves of the Required Fix: it waits, and where it cannot it says so. The exit stays the script's there too, as on main.
