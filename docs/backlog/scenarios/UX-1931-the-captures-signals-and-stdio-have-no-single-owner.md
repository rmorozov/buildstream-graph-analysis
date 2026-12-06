# UX-1931: the capture's signals and stdio have no single owner, so a hangup or a dead terminal loses the run

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 208's two breaker design passes on UX-1825/UX-1826 (`/tmp/brk208-teardown/`, pasted in both task files) | **Serves:** R4, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

The capture's signals belong to run_traced_build's per-call decorator. Its restore, main's except clauses and bga
snapshot's gzip run outside it, and SIGHUP has no handler at all: a closed terminal ends a run with 129 and no status
files (UX-1825). After a hangup stdout and stderr fail with EIO, a dead tee with EPIPE, a full disk with ENOSPC; each
turns the salvage, or the bst shim's own "Stopping" line, into exit 1 or 120 and can leave bst orphaned. Round 208's
two design passes found 27 attacks across owner, sink, re-send order and nesting (UX-1825/1826 pass 2's A1, A2,
A6-A13, and A3's open window before the teardown guard); it needs one design, not a patch.

## Decomposition

surfaces: the capture's and snapshot's entry points, the bst shim, `tools/jobserver/shutdown.py`, `tools/jobserver/_io.py`, stdout/stderr
guards: a pty harness (two SIGHUPs in one millisecond, a hung terminal, a dead tee, /dev/full), the teardown walk widened to main's return
gap: no one place owns a signal or a stream for the life of the process
track: judgement — architect first, the two passes' attacks as its inputs

## Required Fix

One owner per process for SIGINT, SIGTERM and SIGHUP from entry to exit, and a stdout/stderr that cannot change the
exit status; the first signal sets the exit; the build group is stopped before the pool.

## Out of Scope

SIGKILL; a disowned job's hung terminal past what the sink covers.

## Acceptance Test

The pty cases of UX-1825's pass-1/pass-2 attacks: exit 128+first signal, status files whole, bst's group gone before
pool.stop. Mutation: SIGHUP out of the owner (red).
