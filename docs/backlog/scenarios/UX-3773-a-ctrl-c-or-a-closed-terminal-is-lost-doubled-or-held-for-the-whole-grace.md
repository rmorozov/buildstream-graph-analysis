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
(a) *Lost at a step's start* (`UX-2804`): dash alone loses a SIGINT, in a child between its fork and its exec. Just before the group's SIGINT the stop lists the processes of the script's own group that run dash, were
forked and have run no program since (`PF_FORKNOEXEC` in their flags), and have no child; those forked before that scan ended or while the signal was sent, if that took under 0.1 ms, are found just after it. One of
these that runs another program within 0.1 s did not hear: SIGINT once more, to it alone; a `bst build` among them gets SIGTERM, since it has begun nothing.
(b) *The terminal is gone* (`UX-3520`): `bst` raises EIO at its own question, leaves its loop and waits for its jobs to end by themselves. It asks only where its stdout and stderr are both terminals and it was not told
`--no-interactive`. Where a signal that is no Ctrl-C came, both are on one that says EIO, and it still runs 1 s after its SIGINT, it gets one SIGTERM.
(c) *`bst` hangs* (`UX-2430`): after its SIGINT, a `bst` that is stuck is said to be, and the SIGTERM comes then. Stuck is `QUIET_S` = 20 s of looks, one a second, at its whole tree: the same processes each time, none in
state R, D or T, not a byte read or written (`/proc/PID/io`), under 5 ticks of CPU in all. A look that finds any of it begins the 20 s again; a clock that ran while nothing looked counts for one look. The process
that started the `bst build` judges it: a shim its own, a capture inside this one its own, and this one what a script runs by its path; never where `bst` can ask: both streams terminals, and only Ctrl-C came.
`Rejected:` the group stopped, listed, signalled, continued: a shell with job control reports the stop to its script. The SIGINT to every member again: it cuts a cleanup. A shorter grace: a big build needs it.
`Files:` `tools/stop_looks.py`, `tools/bst_run_wrapped.py`
`Guard:` `tests/unit/test_a_ctrl_c_that_was_lost_is_told_again.py`
`Mutation:` no second look; every member told again; one with a child told; no list before the signal; no EIO look; the SIGTERM at once; a hang judged with a job at work, by output alone, or where `bst` can ask
`Class:` product
`Invariant:` one Ctrl-C reaches each process that ran when it came, once; and only a build that shows no sign of work for 20 s loses the rest of its grace
`Proof:` 40 s of dash steps begun at random moments, 1,442 stops: 25 lost the signal and were told, 1 was missed, and no cleanup in 521 stops of four shapes was told; 2 of 8 real `bst` hung in the fetch queue with 0 ticks in 6 s over the whole tree

## Attacks

The breaker's pass on the design, 2026-12-26, before any of it was built.

- **High, measured.** A second SIGINT killed a cleanup: in bash's `( build; collect )` the subshell is listed, hears the first, and then runs its last command in the same pid. Now (a) lists only a dash with no child,
  and only what it runs within 0.1 s is told.
- **High, measured.** A SIGTERM went to a `bst` that was stopping well: with only stdin on the closed terminal it ends in 0.2 s, and lost its summary in 6 of 9. Now (b) wants stdout and stderr there, and waits 1 s.
- **Medium.** What a `bst` writes cannot be seen where it runs by its path, and its own stop waits 15 s twice with no CPU. Now `/proc/PID/io` is read.
- **Medium.** A nested capture and the shim judge the same `bst`, and the outer SIGTERM cut the inner one's wait. Now only the process that started it does.
- **Medium.** The list went by session and the signal by group, so a step in a group of its own was told by its script and by us. Now both go by the group.
- **Medium.** A starved tree, children that take their ticks with them, and a paused container read as quiet. Now R, a changed set or a gap in the looks begins the wait again.
- **Low, dropped.** A `trap`'s cleanup forked inside the 0.1 ms of the send: no such one in 997, and it would hear one signal early.

## Required Fix

After one Ctrl-C or a closed terminal the build ends within seconds of BuildStream's own stop, told once. Where BuildStream itself hangs, the capture says so and does not wait out the grace.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each case of the group: the time from the signal to the exit, and one interrupt seen by `bst`. Mutation: the second look at a build that did not hear.
