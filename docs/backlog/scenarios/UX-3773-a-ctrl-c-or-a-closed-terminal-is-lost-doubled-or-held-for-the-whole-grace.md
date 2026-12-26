# UX-3773: a Ctrl-C or a closed terminal is lost, doubled or held for the whole grace

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `capture` · interrupt

**Guard:** none — open, no guard named yet

## Motivation

A capture that a script runs is stopped by a signal that passes a shell, a shim and BuildStream. dash drops it as it starts a command, `timeout` sends it twice, a closed terminal leaves `bst` asking nobody, and grpc in `bst` can deadlock. The user then waits up to 300 s, or `bst` is told twice and drops its summary. An ordinary build script can meet the first.

The lines that wait with it: `dev_lows.py --group capture interrupt`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-2430`](UX-2430-bsts-fetch-threads-deadlock-in-grpc-after-a-ctrl-c-early-in-the-build.md) bst's fetch threads deadlock in grpc after a Ctrl-C early in the build. *Filed after 2026-12-13, not run again.*
- [`UX-2804`](UX-2804-a-ctrl-c-as-a-script-starts-a-step-waits-out-the-grace.md) a Ctrl-C as a script starts a long step waits out the grace. *Filed after 2026-12-13, not run again.*
- [`UX-3520`](UX-3520-a-closed-terminal-holds-a-script-capture-for-the-grace.md) a terminal that closes holds a script's capture for the grace. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `tools/bst_run_wrapped.py`, `tools/capture_owner.py`, `tools/process_tree.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Decision

`Route:` three looks during a stop, each on positive evidence, none on a guess.
(a) *Lost at a step's start* (`UX-2804`): dash alone loses a SIGINT, in a child between its fork and its exec. Just before the group's SIGINT the stop lists the processes of the script's session that still have
their parent's command line, with those younger than the scan (`/proc/loadavg` names the last pid), and just after it those forked while it was sent, if that took under 0.2 ms. One of these that runs another program
afterwards did not hear: SIGINT once more, to it alone; a `bst build` among them gets SIGTERM, since it has begun nothing. A cleanup that a `trap` starts is forked later, so it is in no list.
(b) *The terminal is gone* (`UX-3520`): `bst` raises EIO at its own question, leaves its loop and waits for its jobs to end by themselves. Where a signal that is no Ctrl-C came and a `bst` run by its path has
fd 0, 1 or 2 on a terminal of ours that says EIO, it gets one SIGTERM.
(c) *`bst` hangs* (`UX-2430`): after its SIGINT, a `bst` whose whole tree used under 5 ticks of CPU in `QUIET_S` = 20 s, with nothing in state D or T, and that wrote nothing in it, is stuck: that is said, and the SIGTERM
comes then. Not where `bst` can ask: its stdout and stderr both terminals, and only Ctrl-C came.
`Rejected:` the group stopped, listed, signalled, continued: a shell with job control reports the stop to its script. The SIGINT to every member again: it cuts a cleanup. A shorter grace: a big build needs it.
`Files:` `tools/bst_run_wrapped.py`, `tools/process_tree.py`
`Guard:` `tests/unit/test_a_ctrl_c_that_was_lost_is_told_again.py`
`Mutation:` no second look; every member told again; no list before the signal; no EIO look; a hang judged with a job at work, by output alone, or where `bst` can ask
`Class:` product
`Invariant:` one Ctrl-C reaches each process that ran when it came, once; and only a build that shows no sign of work for 20 s loses the rest of its grace
`Proof:` 40 s of dash steps begun at random moments, 666 stops: 4 lost the signal and all 4 were told, 0 of 997 cleanups were; 2 of 8 real `bst` hung in the fetch queue with 0 ticks in 6 s over the whole tree

## Required Fix

After one Ctrl-C or a closed terminal the build ends within seconds of BuildStream's own stop, told once. Where BuildStream itself hangs, the capture says so and does not wait out the grace.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each case of the group: the time from the signal to the exit, and one interrupt seen by `bst`. Mutation: the second look at a build that did not hear.
