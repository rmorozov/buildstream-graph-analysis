# UX-3230: a stderr that nobody reads holds a stopped capture for ever

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 285's second breaker pass, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_run_wrapped.py` · failed-write

**Guard:** none — open; the Acceptance Test names it

## Motivation

`_to_stderr` is a blocking write. With stderr a pipe that is full and whose reader is alive and does not read (a stopped `less`, a
hung log collector), one SIGTERM to a capture whose script waits for `bst build &` ends the build 2 s later, and the capture itself is
still there at 70 s, on main `68951f237` too (`ERR=block SIG=15 b.py TREE bg_wait`). The line of `UX-2960` on the wait adds one more
such write: the build is over and the capture still there at 12 s, where main ended at 1.9 s (`ERR=block b.py TREE left_plain`).

## Decomposition

surfaces: `_to_stderr` and its callers in `tools/bst_run_wrapped.py`
input classes: stderr a full pipe with a live reader, a stopped terminal, a file; before a signal, in a stop, in the wait for a left build
gap: the wrapped log waits for room or a signal (`_Log`), bga's own lines wait for room alone

## Required Fix

A line of bga that stderr has no room for costs a stop no more than a bound, and is dropped after it.

## Out of Scope

The echo of the build's own output, which waits on purpose (`UX-1931`).

## Acceptance Test

Both commands above end within 10 s of the signal, or of the build's end, with the exit status they have when stderr is read (container).
