# UX-3773: a Ctrl-C or a closed terminal is lost, doubled or held for the whole grace

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Lows:** `capture` · interrupt

**Guard:** `tests/unit/test_a_ctrl_c_that_was_lost_is_told_again.py`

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
these that runs another program within 0.1 s did not hear; nor did one, under a dash, that ran it by then and that a SIGINT would have ended: SIGINT once more, to it alone; a `bst build` among them gets SIGTERM, since it has begun nothing.
(b) *The terminal is gone* (`UX-3520`): `bst` raises EIO at its own question, leaves its loop and waits for its jobs to end by themselves. It asks only where its stdout and stderr are both terminals and it was not told
`--no-interactive`. Where both are on one that says EIO, and it still runs 1 s after its SIGINT, it gets one SIGTERM.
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
- **Low, dropped.** A `trap`'s cleanup forked inside the 0.1 ms of the send: no such one in 997, nor in 337 beside six busy processes, and one in 13 runs of a guard; it would hear one signal early.

On the code, the same day, no High:

- **Medium, measured.** The SIGTERM for a lost terminal went to a `bst` that the script's cleanup began after the SIGINT: a push was cut after 0.7 s, 5.5 s and whole on main. Only one that was there when the SIGINT
  went out is judged now, for this and for being stuck.
- **Suspect, closed.** A `bst` under `timeout` is told a second later than the group, and the SIGTERM came at the same time. It is judged a second later too.
- **Low, dropped.** `( trap 'exec ./prog' INT; read x < fifo )` in dash heard and is told again: a shell that runs a new program inside a step's trap is not to be told from one that lost it.

The verifier's, the same day:

- **Asked, measured.** `/proc/PID/io` does not count what a socket's own calls move, so a transfer under 5 ticks of CPU in 20 s reads as nothing. `bst` 2.8.2 ends its jobs at once and gives its daemon 15 s, however slow the
  link: a push at 1 kB/s and one at 200 B/s ended in 20.0 s with the summary, neither called stuck. A `bst` that waited longer than 20 s for a socket alone would be.
- **Low.** No free descriptor for (a)'s list kept the SIGINT back. It goes to the group without the list now.

The breaker's on the fixes, the same day, no High:

- **Low, measured, on main too.** A capture inside a capture waited out its grace when the terminal closed, for it is told with a SIGINT, as by a Ctrl-C. A terminal of its own that is gone says as much as a SIGHUP does now.

CI's on the round's head, the same day:

- **Medium, closed.** A step forked in the send that ran its program before the look after it was missed, for the look wanted one still before its program: `[the send-1]` red once in CI. Such a one is told now where
  `/proc/PID/status` has SIGINT neither caught, ignored, blocked nor pending: one that got it in that state is dead. One that catches it by then may have heard, and is left to the grace.
- **Medium, closed.** The kernel's exec changes the program, the flag and the handlers one after another, and a look between them took such a step for neither kind: 121 of 5,033 missed where the look came 0 to 0.6 ms after
  the send. It looks up to 20 times now: 0 of 4,982 (`docs/audits/data/round-332/look_during_an_exec.py`).

The breaker's on that change, no High:

- **Low, dropped.** A step begun in the send whose one-shot handler (`SA_RESETHAND`) heard, and has put SIGINT back to default before the look, is told again: 3 of 899 of a C program made for it, and main's look does it
  too. A step that resets it later, in perl or in dash, was told in 0 of 25.
- **Low, dropped.** With exactly one free descriptor `Starting` fails and keeps it, on the round's earlier head too; the signal goes out.
- **Measured.** A real `Cell` with such a step: 0.16 s, and 10.2 s with a grace of 8 s before. 2 of 4,373 steps are still missed, each forked in a send of 0.1 ms or more, as decided.

## Required Fix

After one Ctrl-C or a closed terminal the build ends within seconds of BuildStream's own stop, told once. Where BuildStream itself hangs, the capture says so and does not wait out the grace.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each case of the group: the time from the signal to the exit, and one interrupt seen by `bst`. Mutation: the second look at a build that did not hear.

## Outcome

Closed in round 332, 2026-12-26. Real BuildStream 2.8.2 where it says `bst`; the main column is `24a3b8fce`:

```text
                                                     main                     this row
dash, 40 s of steps, a SIGINT at a random moment     50 of 306 lost, 39 of 244   25 of 26 lost ones told, in 1,442 stops
a cleanup, in 521 stops of four shapes               -                        none told twice
`bst` by its path, its terminal closed               20.2 s of a 20 s grace   1.3 s
the same under `timeout`                             20.2 s of a 20 s grace   1.3 s
a `bst` that hung as it was stopped, grace 300 s     the whole grace          21.3 s, and said
`bst` with a slow download, a deaf sandbox           -                        0.4 s to 4.0 s, its summary kept
`bst` in a push at 20 kB/s, 1 kB/s, 200 B/s          -                        20.0 s, never called stuck, its summary kept
```

Commands, fixtures and a second run's output: `docs/audits/round-332.md`, "The real builds, again", with its scripts in `docs/audits/data/round-332/`.

The first row's loads differ: main's prototype slept between stops, so its rate is higher. Under `bash` 0 of 239 were lost, and none is looked for.

`UX-2430`'s, `UX-2804`'s and `UX-3520`'s cases are the first, second and fourth part of the table. 35 mutations, each red over a green baseline, two of them by a time limit.

Lows of `capture` · interrupt: a TERM just after `bst` started with SIGINT ignored ends it in 1.7 s to 2.0 s now; `timeout --foreground` gives its program two SIGINTs without `bga` too (2, 1 without `timeout`);
of the five others three were forced by a pause or a `kill -STOP` at one instant, one by a Ctrl-C 0.5 s after the grace and a SIGTERM ended together, and one by a wrapper named `bst` under `timeout`; they are dropped.

Deviation: a new module, `tools/stop_looks.py`. The summary of a stuck `bst` is lost, as at the end of the grace.
