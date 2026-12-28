# UX-3774: a signal leaves a directory, a mount or a process behind

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Lows:** `capture` · mixed-files, `tracer` · mixed-files, `report` · mixed-files, `capture` · slow

**Guard:** `tests/unit/test_a_signal_leaves_nothing_of_ours_behind.py`

## Motivation

What a command makes before a signal comes is not always taken back: the unpacked copy of a bundle, a snapshot's directory, a FUSE mount in BuildStream's cache, a process of the `bst show` beside the build. On a build host that runs hundreds of captures these add up. `UX-3752` is about the files of one capture's folder and not about these.

The lines that wait with it: `dev_lows.py --group capture mixed-files`, `dev_lows.py --group tracer mixed-files`, `dev_lows.py --group report mixed-files`, `dev_lows.py --group capture slow`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-2434`](UX-2434-a-show-descendant-that-hops-or-calls-setsid-escapes-the-session-sweep.md) a show descendant that hops or calls setsid escapes the session sweep, which has no wall bound. *Filed after 2026-12-13, not run again.*
- [`UX-3740`](UX-3740-a-viewed-bundle-leaves-its-copy-when-the-viewer-is-ended.md) `bga view` on a bundle leaves its unpacked copy behind when a signal ends it. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `bga/bundle.py`, `tools/bga_snapshot.py`, `tools/process_tree.py`, `tools/bst_show_beside.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Decision

`Route:` (a) *A reader's scratch* (`UX-3740`): `bga/scratch.py` makes every directory that `bga` deletes at its end, and lists its name before it exists. While one is listed, SIGTERM and SIGHUP at
their default action have a handler that blocks all three signals, removes the list, gives the default back and sends the signal again, so the status is the signal's; pid 1, which no such signal ends, exits with 128 + its number. The handlers go with the last directory. `serve` makes its own before its threads, which can set none. Under a capture's owner the
handler is the owner's, which raises, and `finally` removes.
(b) *A snapshot's directory*: `take_snapshot` removes the one it made if anything raises before the build began.
(c) *The extraction's directory*: made inside the `try` that removes it, its name carrying a hash of the run directory's; whoever holds that directory's lock removes one that a `kill -9` left. An interrupted analysis says where the earlier report is.
(d) *The show's session* (`UX-2434`): its sweep ends at `GRACE_S` of wall time, not after 100 rounds; what leaves the session is still below the capture, a subreaper from the first signal, whose own sweep ends it.
(e) *The kill step on a busy host*: a death counts for another look only where the dead one's parent is a member, this process or init, and one that vanished unseen for three looks at most.
`Files:` `bga/scratch.py`, `bga/run_store.py`, `bga/cli.py`, `tools/bga_view.py`, `tools/bga_timeline.py`, `tools/bga_snapshot.py`, `tools/bst_show_beside.py`, `tools/process_tree.py`, `tools/bst_native_build_tracer.py`
`Guard:` `tests/unit/test_a_signal_leaves_nothing_of_ours_behind.py`
`Mutation:` one directory not listed; no handler for SIGHUP; the signal not sent again; pid 1 left running; a second signal let in; the name listed late; the snapshot's kept; the sweep by rounds; any death counts
`Class:` product
`Invariant:` a directory, mount or process that a command made is listed from the instant it exists, and is gone at an end by SIGINT, SIGTERM or SIGHUP, with the status the signal gives
`Proof:` `bga view` and `bga analyze` of a bundle under each of the three signals: SIGTERM and SIGHUP leave the copy on main, SIGINT does not

## Attacks

The breaker's pass on the design, 2026-12-26, before any of it was built.

- **Medium, measured.** As pid 1 of a container the process ran on with its directory deleted, since the kernel drops such a signal. It exits now.
- **Medium, measured.** A second signal 30 ms into the removal left 13,400 of 20,000 files. All three are blocked now until the last file is gone.
- **Medium.** Signals blocked in the main thread do not hold once a server has others: the name is listed before the directory is made.
- **Medium, narrowed.** Nothing ends a `setsid` child of the `bst show` where the build ends by itself, for no signal made this process a subreaper. `bst` starts none, so the invariant names the three signals only.
- **Low, narrowed.** SIGQUIT leaves the copy: it asks for a core as it stands.
- **Suspect, not shown.** A chain of forks that uses up the three looks of (e). `ROUNDS_S` bounded the same chain before.

On the code, the same day, no High:

- **Medium, measured.** `bga bundle --load` unpacked in `.bga` and renamed into `.bga/runs`, which may be a link to another disk: a traceback. It unpacks beside its target now.
- **Low, measured.** Two loads of one bundle at once: one ended in a traceback. It finds the other's now.
- **Low, measured.** The extraction's directory took its run's name whole, so a long one was refused. It takes 16 digits of a hash.
- **Low, measured.** A second Ctrl-C during the removal at the exit left files, on main too. It waits now.
- **Low, accepted.** A SIGTERM waits for a long call in C, 1.1 s in the parse of 4,000,000 objects, since a handler of Python's runs between two of its own steps.

The breaker's on the fixes, the same day, no High:

- **Medium, measured, on main too.** A second load of a bundle that is there wrote each file again: a Ctrl-C while it did left `plane2.log.gz` at 0 of 157,286,400 bytes, and the next load refused the capture as another one. It writes nothing now.
- **Low, measured.** A second Ctrl-C taken by a thread of `bga view`'s server still cut the removal. The signals are ignored in the whole process while it runs, and held in the main thread while
  that is set (the last pass: 9 of 210 exits under a SIGINT each 0.3 ms left it).
- **CI, measured.** The handler outlived the command that set it, in a program that calls `bga` in its own process: two tests met it, and a SIGTERM ended the worker. It goes with the last directory now.
- **Low, measured.** A signal just as the last directory went was dropped by Python, 1 of 200 under a loop; and a Ctrl-C as the page asked for its timeline left that directory, 3 of 320, before this fix too. Signals are held
  while a handler changes, and no thread makes a directory once the removal began.
- **Low, measured.** A load ended by `kill -9` left a `.loading-` directory that nothing listed or removed. The next load and a prune remove one that is an hour old.

## Required Fix

What a command creates is named at once in one place, and the owner of its signals takes it back at any end that it lives to see.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each case under SIGINT and SIGTERM: no directory, no mount and no process of ours is left. Mutation: one of them not named.

## Outcome

Closed in round 332, 2026-12-26. `bga view` and `bga analyze` of a bundle, main `24a3b8fce` then this row:

```text
             main                      this row
SIGINT       nothing left              nothing left
SIGTERM      the unpacked copy         nothing left, status -15
SIGHUP       the unpacked copy         nothing left, status -1
```

`bga view` under SIGTERM at a random moment while a thread renders: 146 runs, nothing left. A Ctrl-C before the capture proper left a snapshot's directory at each of two places, none now. The sweep of a
`bst show` whose member does not die ends at 2 s and not after 100 looks at `/proc`; the kill step beside other work that dies in every look, 5 s then, ends in 2 s.

32 mutations, each red over a green baseline, one of them by a time limit.

Lows: five end with this row, `c5aaf5e`, `0b3c537`, `9052541`, `2db0257` and `78a9560`. A dead FUSE mount after the kill step is not seen any more (0 of the mounts left where a stopped `bst` was killed). The rest are dropped: names that only a user's own link,
hard link or network namespace gives, a read-only directory, a mode set by hand on a run file, a TERM in the copy of a script's books, and `plane2-resource.json`, whose one name for each directory is the layout's.

Deviation: a new module, `bga/scratch.py`. `UX-2434`'s descendant that calls `setsid` is ended by the capture's own sweep at a signal and not at a normal end; `bst show` starts none.
