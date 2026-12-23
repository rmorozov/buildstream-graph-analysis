# UX-2530: under gnome-session-inhibit the pool stops while bst still builds

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 241's breaker on UX-1931, real BuildStream 2.8.2, 2026-12-22 (`leader.py wt gnome INT`; the base does the same and leaves 22 processes) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_sleep_lock_stands_beside_the_build.py`

## Motivation

`--inhibit` on a GNOME machine launches `gnome-session-inhibit ... bst build`, which puts its child in a process group
of its own. bga signals the group it started, so an interrupt ends the inhibitor and never reaches bst: bga reads "the
build ended", the pool's status landed at 0.53 s while bst, casd, 3 `buildbox-run` and 6 `bwrap` were alive, and
`build.log` has no Pipeline Summary. Since UX-1931 the final sweep ends the tree, after the report. `systemd-inhibit`
alone and `--bst-patch jobserver --inhibit` are not affected.

## Decomposition

surfaces: `tools/bst_run_wrapped.py` (`_stop_build`, `start_build`), `bga/suspend.py` (`inhibit_argv`)
input classes: systemd-inhibit; gnome-session-inhibit; both; a launcher that forks and changes group
guards: a fake inhibitor whose child is in its own group: bst takes SIGINT and has ended before pool.stop

## Decision

Read in gnome-session 46.0's `tools/gnome-session-inhibit.c`: it forks, `setpgid`s its child and waits; it returns 0 when
the child died of a signal; refused by the session bus it returns 1 and never starts the child. `systemd-inhibit` refused
returns 1 the same way. So the launcher loses the interrupt, the exit status and, refused, the build.

```text
Route:     No launcher stands between. Each inhibitor holds its lock beside the build, over a command of our own that
           says `held` and then reads a pipe to its end (`sh -c 'echo held; exec cat'`), in a session of its own. bst is
           started as without `--inhibit`. The pipe is closed when the build has ended, and by the kernel when bga dies.
           One inhibitor each, so a refused one costs only its own lock. The wait for `held` is an open span of at most
           10 s for all of them, before the log's first line; a refusal or a silence is one log line naming the reason,
           and the build runs. `bga capture run` without a wrapped log holds them the same way. A lock that ended before
           the build is named on stderr.
Rejected:  Signalling bst's own group behind the launcher: the pipe's drain, the reap, the exit status and the keeper
           would each need the launcher's case. `--inhibit-only`: systemd-inhibit has none, and it outlives a killed bga.
Files:     bga/suspend.py tools/bst_run_wrapped.py tools/bst_native_build_tracer.py docs/guides/cli.md
Size:      120
Guard:     test_the_sleep_lock_stands_beside_the_build.py: a fake inhibitor that `setpgid`s its child, one SIGINT, bst's
           summary in the log and bst ended before the pool's first stop
Mutation:  start bst under the inhibitor again; no deadline; a wait no signal reaches; let go before the build
Class:     product (R4)
Invariant: The process bga started is bst, whatever `--inhibit` found. The lock lives no longer than bga and no shorter
           than bst, and its loss changes no exit status.
Proof:     "is the lock held": the line the holder prints, which only an inhibitor that got its lock starts. "is bga
           there": the pipe's write end, which only bga has (close-on-exec).
Split:     one track, with UX-2531 and UX-2554
```

## Attacks

Breaker design pass (opus, 2026-12-23, main bc803a00b) over the round's seven rows, no new High. "A:" is the answer.

1. **Medium · ordering** - lines said after the clock's start make a log that ends there read as a build that began.
   A: locks first, then `Executing command:`, their lines, the clock, the build.
2. **Medium · signal** - the wait is a held span and a session manager may hang. A: each poll is open; one deadline for
   all inhibitors.
3. **Medium · identity** - the final sweep ends a holder as the build's. A: it is in `owner.known`.
4. **Low · signal** - an inhibitor dead with its output still open by a child is waited for. A: its exit ends the wait.
5. **Low · unrun-mode** - the launch path without `--wrapped-log` never took a lock. A: it does.
6. **Low · failed-write** - the holder's `echo` into a closed pipe. A: the pipe is open until the release.

### Pass 2, on the code

7. **Medium · unrun-mode** - the wait for a lock was in `build_wall_us` and the host series, 13.2 s of a 2.4 s build. A:
   the locks are taken before both. Under a script they are the shim's, and in the script's time.

### Pass 3, on that answer

8. **Medium · ordering** - with the locks before the log, a Ctrl-C in the wait left an earlier build's log at the path, and its
   run directory was extracted as this one's; main does it for a signal before the pool. A: an earlier log is emptied, or
   refused, before the pool and the locks.

## Required Fix

The stop signals and waits for bst itself, not only the process bga started, when a launcher stands between them.

## Out of Scope

Which inhibitor is chosen.

## Acceptance Test

A fake inhibitor that starts its child with setpgid, one SIGINT: the fake bst prints its summary and has exited before
the pool's first stop row. Dropping the wait for bst reddens it (container).

## Outcome (round 260, 2026-12-23) — 🟢 Done

**Premise:** held, and wider: refused by the session bus, an inhibitor starts no build at all.

### The gap and the close, measured

BuildStream 2.8.2, gnome-session-inhibit 46.0 and systemd-inhibit on a mock bus, one Ctrl-C mid build (`run.sh`):

```text
                                  main                                 here
Ctrl-C                            no Pipeline Summary, bst swept       bst's own summary, 0.5 s, nothing left
the bus refuses the lock          exit 1, no build                     exit 0, the build whole, one line says which lock
an inhibitor that never answers   the build never starts               builds after 10 s, none of it in `build_wall_us`
```

### Mutations verified red and reverted

12: bst under the inhibitor again, no deadline, one deadline each, a wait no signal reaches, a lost lock unsaid, the
holder unknown to the sweep, let go before the build, the shim forgetting `--inhibit`, the lines after the clock, the wait timed as the build's, an earlier log kept.
The holder's needed a guard of its own: closing the pipe ends it on every healthy path.

### Deviation from the Required Fix

No launcher stands between bga and bst, so there is no second process to signal. A refused lock no longer ends the run.
