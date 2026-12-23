# UX-2683: a `bst` shim killed outright leaves its build running after the capture

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 251's sixth breaker pass, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py`

## Motivation

`bga capture run -- ./build.sh`: the shim that records the script's `bst build` is killed with SIGKILL (an OOM kill does
it). `bst` has a session of its own, so it goes on; a script that ignores the status exits 0, and the capture ends beside
a build still running. The log has no `Return code:`, so the run is unfinished (`UX-2682`), and nothing says why.

## Decomposition

surfaces: `run_wrapper_command`, `_record_build` in `tools/bst_run_wrapped.py`; `builds` in `tools/capture_owner.py`
inputs: the shim killed while `bst` prints, and while it is silent; a wrapper that goes on, and one that ends
gap: the parent reads the shims' records and stops what they name only when it is itself stopped
track: judgement

## Decision

```text
Route:     The shim that records the build takes a lock on a file made before the script starts, writes one byte over in
           place once it has it, and again when its build is over. The kernel gives the lock back when the shim dies,
           whatever ended it. A lock that was held, is free, and has no "over" is a build nobody watches; a lock that was
           refused says nothing, and then nothing is ended. It is looked for when the script ends, for
           up to 1 s while a shim holds it, since a killed one takes a moment to die. The capture says so, sends SIGTERM to all that carries the mark this shim alone gives its `bst`, SIGKILL 2 s later, and exits
           1 where the script exits 0. In the stop of a Ctrl-C a `bst` whose shim is gone keeps its grace: it gets one SIGTERM,
           which frees one hung on its SIGINT, and what carries the mark once the stop is over is ended then.
Rejected:  The shim's pid and start time as its name, the first design: 1 ms after a `kill -9` it reads as alive, and in a pid
           namespace of its own as dead (Attacks 1 and 2). Two renames for the byte, the second design (Attack 8). SIGINT and the
           grace, as at a Ctrl-C: BuildStream 2.8.2 prints at a
           SIGINT, and with the reader of its output gone it hangs, still there after 12 s; SIGTERM ends it in 0.1 s.
           PR_SET_PDEATHSIG on `bst`: `buildbox-casd` outlives every one of its deaths. The records in `shims.txt` as the
           list to end: they name `bst`, not what it leaves. The log's `Return code:`: a build bga stopped has none either.
Files:     tools/bst_run_wrapped.py tools/process_tree.py tools/capture_owner.py docs/guides/cli.md
Size:      90
Guard:     test_a_build_run_through_a_wrapper_script_is_captured.py
Mutation:  no look when the script ends, or one look alone; none during a stop; the exit left at 0; `bst` alone ended; the
           lock not asked
Class:     product (R1, R4)
Invariant: When a capture of a script ends, no process carries the mark of a recording shim that is gone.
Proof:     "is its shim gone": the lock, which that shim alone takes and the kernel alone gives back. "is the build over":
           the byte, written by that shim, read once the lock is free, so nothing changes it any more. "is this
           process of that build": the shim's directory in the environment the kernel keeps from its exec, under a name set
           for this one `bst`, or a parent that had it.
```

## Attacks

Breaker, on the design and its prototype (opus, 2026-12-23), **new Highs: 2**. The second design answers them.

1. **High · ordering** - `timeout -s KILL 5 bst build || true` as the script's last line: the shim is still dying at the look, exit 0,
   12 processes left on real bst. A: the look goes on for up to 1 s while a shim holds the lock, and through a stop.
2. **High · identity** - a script that runs `bst` in a pid namespace of its own: the healthy build was taken for a dead shim's
   and killed. A: a lock, no pid.
3. **Medium · ordering** - a shim between its log's open and its name (2 ms) was called gone. A: it has the same second.
4. **Medium · ordering** - a build that ends between the listing and the look. A: "over" is read after the lock was free.
5. **Medium · ordering** - a child with a cleared environment that ignores SIGTERM lost its marked parent and survived. A: what
   was once found stays found. One that lost its parent before the look is not (real `bwrap` carries the mark).
6. **Medium · signal** - UX-2801's.
7. **Low** - no free descriptor read as "over". A: the lock's is opened before the build. A build whose shim is killed between its
   end and its "over" still exits 1.

### Pass 2, on the code

Breaker (opus, 2026-12-23, head 8419c4806), **new Highs: 1**.

8. **High · failed-write** - a refused lock or rename (NFS, a script's `chmod -R a-w .bga`) read as a dead shim: a healthy build
   ended or a finished one given exit 1. A: only a lock that was seen held says anything, and the byte goes through a file that
   is open already. The lock is asked for writing, which NFS wants, and never waited for.
9. **Low · ordering** - a Ctrl-C in the 1 s look gave a healthy build the 2 s sweep. A: a signal raises there, and the stop follows.
10. **Low** - a script that takes the log away and builds again: its second shim held no lock. A: it takes the first one's.

### Verifier, on the code

11. **A `timeout -k 1` that killed the shim in a stop** cut the 300 s grace of its `bst` to 2 s, and reddened
    `test_the_kill_step_leaves_no_process_of_the_build.py`. A: one SIGTERM and the same grace. On real bst 2.8.2 with its reader
    gone, SIGINT and 2 s later SIGTERM: gone 0.1 s after the SIGTERM.

### Pass 3, on the code

Breaker (opus, 2026-12-23, head 947319a0a), **new Highs: 0**.

12. **Medium · ordering** - a shim killed in a stop left what its `bst` had in a session of its own (real bst, both killed 4 ms after
    the Ctrl-C: 6 sandbox processes; main's too). A: the mark is looked for once more after the stop.
13. **Medium · ordering** - under a capture inside a capture the marked `bst` is the outer capture's shim, which counted the SIGTERM
    as a second Ctrl-C. A: a shim is not told; it reads its own `bst`.
14. **Low · signal** - a shim interrupted between its lock and its build was called dead. A: "over" is written on every way out.

Declined: a filesystem that refuses a write in place when it is full (btrfs), a suspect with none here to try; a shim killed between its log's open and its lock (20 microseconds, no build begun) ends as on main; a killed shim that
takes over 1 s to die, as under a slow core dump.

## Required Fix

A build whose shim is gone is stopped when the wrapper ends, and the capture says so and exits non-zero.

## Out of Scope

`bga` itself killed with SIGKILL.

## Acceptance Test

A silent fake `bst` under a wrapper that exits 0, its shim killed: no process of the build is left, and the exit is not 0.
A mutation that skips the sweep reddens it.

## Outcome (round 269, 2026-12-23) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

BuildStream 2.8.2, `--builders 3`, three sandboxes running, the shim killed with SIGKILL:

```text
                                        main                                  here
script ignores it and exits 0           exit 0, whole build still running     exit 1, nothing left 0.1 s after the script
`timeout -s KILL 5 bst build || true`   exit 0, build runs on                 exit 1, nothing left
shim and bst killed 4 ms into a Ctrl-C  6 sandbox processes left              nothing left 0.3 s after the kill
SIGINT to a bst nobody reads            still there after 12 s                SIGTERM ends it in 0.1 s
```

The first row, as a script; three `manual` elements that sleep over a busybox runtime:

```sh
# in a copy of a BuildStream 2.8.2 project whose elements run for 20 s; $TREE is the bga checkout
printf '#!/bin/sh\nbst --builders 3 --option secs 20 build all.bst\nexit 0\n' > w.sh; chmod +x w.sh
PYTHONPATH=$TREE python -m bga.cli capture run --wrapped-log ../log . ../o.json -- ./w.sh > ../out 2> ../err &
until [ "$(grep -c 'START   Running commands' ../log 2>/dev/null)" = 3 ]; do sleep 0.2; done
pkill -KILL -f bst-shim/bst; wait $!; echo "exit $?, left: $(ps -eo stat=,comm= | grep -v ^Z | grep -cE ' (bst|buildbox|bwrap)')"
grep -h "gone before" ../err
```

```text
main c1e836e6a   exit 0, left: 14
here             exit 1, left: 0
                 bga: bga's own `bst` was gone before the build it recorded had ended: stopping that build.
```

The Acceptance Test, `python -m pytest -n 4 tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py -k stopped_with_the_wrapper`:

```text
main's tools     6 failed
here             6 passed
```

### Mutations verified red and reverted

Each is one edit of `tools/`, then `python -m pytest -n 2` over the whole guard file; each red (none at the script's end: 13 failed):

```text
the look           none at the script's end; one alone; deaf to a signal; none for a shim about to lock; one for no build at all
the lock           not asked; a "held" said without it; not read again after it; "over" never written, or only after a build
what is ended      the recorded `bst` alone; nothing below it; what was found once forgotten; a reused pid; one mark for every `bst`
during a stop      nothing told; told again and again; the 2 s end in place of the grace; every recorded `bst` told; an outer shim
                   told; nothing swept afterwards
what is said       nothing; the exit left at 0; a refused stderr that ends the ending; not "over" once ended
```

One stays green and is equivalent: the first read of the byte, which the read after the lock repeats.

### Deviation from the Required Fix

Wider: a shim killed during the stop of a Ctrl-C too. `buildbox-casd` always outlives a `bst` ended by SIGTERM, so the end is by the
mark and never by `bst` alone.
