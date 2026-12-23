# UX-2683: a `bst` shim killed outright leaves its build running after the capture

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 251's sixth breaker pass, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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
Route:     The shim that records the build takes a lock on a file made before the script starts, and renames that file once it
           has it and again when its build is over. The kernel gives the lock back when the shim dies, whatever ended it. A
           lock that is free over a build that is not over is a build nobody watches: looked for when the script ends, for
           up to 1 s while a shim holds it, since a killed one takes a moment to die, and all through the stop of a Ctrl-C.
           The capture says so, sends SIGTERM to all that carries the mark this shim alone gives its `bst`, SIGKILL 2 s
           later, and exits 1 where the script exits 0.
Rejected:  The shim's pid and start time as its name, the first design: 1 ms after a `kill -9` it reads as alive, and in a pid
           namespace of its own as dead (Attacks 1 and 2). SIGINT and the grace, as at a Ctrl-C: BuildStream 2.8.2 prints at a
           SIGINT, and with the reader of its output gone it hangs, still there after 12 s; SIGTERM ends it in 0.1 s.
           PR_SET_PDEATHSIG on `bst`: `buildbox-casd` outlives every one of its deaths. The records in `shims.txt` as the
           list to end: they name `bst`, not what it leaves. The log's `Return code:`: a build bga stopped has none either.
Files:     tools/bst_run_wrapped.py tools/process_tree.py docs/guides/cli.md
Size:      90
Guard:     test_a_build_run_through_a_wrapper_script_is_captured.py
Mutation:  no look when the script ends, or one look alone; none during a stop; the exit left at 0; `bst` alone ended; the
           lock not asked
Class:     product (R1, R4)
Invariant: When a capture of a script ends, no process carries the mark of a recording shim that is gone.
Proof:     "is its shim gone": the lock, which that shim alone takes and the kernel alone gives back. "is the build over":
           the second rename, made by that shim, read once the lock is free, so nothing changes it any more. "is this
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
   end and the second rename still exits 1.

## Required Fix

A build whose shim is gone is stopped when the wrapper ends, and the capture says so and exits non-zero.

## Out of Scope

`bga` itself killed with SIGKILL.

## Acceptance Test

A silent fake `bst` under a wrapper that exits 0, its shim killed: no process of the build is left, and the exit is not 0.
A mutation that skips the sweep reddens it.
