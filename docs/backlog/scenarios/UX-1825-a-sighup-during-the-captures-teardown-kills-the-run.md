# UX-1825: a SIGHUP during the capture's teardown kills the run before its status files

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 202's UX-1590 verifier | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

No handler is installed for SIGHUP during a capture, so `_swapped_in` never takes it over: a SIGHUP as the second
signal (a closed terminal) ends the run with exit 129 and the admission status file missing. SIGTERM as the second
signal is deferred and the books land. Same on 973fd4d6.

## Decomposition

surfaces: the tracer's signal setup in `tools/bst_native_build_tracer.py`; `_teardown_signals` in `tools/jobserver/shutdown.py`
guards: SIGHUP as the first and second signal under tracer2.py
gap: a default-action signal is never deferred
track: judgement - treat SIGHUP as SIGTERM for the capture

## Decision

```text
Route:     `_sigterm_is_an_interrupt` takes SIGHUP over as it does SIGTERM (`_INTERRUPT_SIGNAL="SIGHUP"`, raise
           KeyboardInterrupt, restore on exit); SIGHUP at SIG_IGN on entry is left alone, so nohup keeps working. The
           handler first points fds 1 and 2 at /dev/null where they are a tty, so the salvage prints cannot hit EIO.
           `_given_back` re-sends a pending HUP before TERM and INT, so that redirect always runs. 129 joins
           INTERRUPT_EXIT_STATUSES.
Rejected:  `_swapped_in` defers SIG_DFL (books land but the run still dies 129 with no salvage, and every pool
           caller's restore changes); SIG_IGN (EIO still breaks the prints); catching EIO at each print (dozens of
           sites); a handler only around the teardown (a first SIGHUP mid-build is the same death)
Files:     tools/bst_native_build_tracer.py (363, 376-397); tools/jobserver/shutdown.py (`_given_back` 122-123);
           tests/unit/test_a_sighup_stops_the_capture_like_sigterm.py;
           tests/unit/test_a_sigterm_snapshot_reads_as_an_interrupt.py (SIGHUP, 129); the walk draws HUP
Size:      85
Guard:     the shared walk with HUP first and second; the new file runs the capture in a subprocess with SIGHUP at
           SIG_DFL and stderr on a pty whose master closes before the second signal: exit 129, three status files,
           books whole. A second case under SIG_IGN: the build completes.
Mutation:  no HUP handler (129, status missing; walk red); no fd redirect (exits 1); TERM ahead of HUP in
           `_given_back` (INT-then-HUP on the pty exits 1); handler over SIG_IGN (nohup case red); 129 dropped
Class:     product (R4)
Invariant: UX-1826's, for all three signals first or second; plus no write after a SIGHUP reaches a tty
Proof:     "has the capture taken SIGHUP over" -> signal.getsignal(SIGHUP) holds the wrapper's handler from entry to
           exit; only the main thread can set it, and inside only `_swapped_in` and `_given_back` touch it, saving and
           restoring. "which signal ended the run" -> `_INTERRUPT_SIGNAL`, written only by that handler on the main thread.
Split:     one track, two commits in one worktree: UX-1826 then UX-1825 (same interrupt path and walk; 1825's
           "stderr names it" needs 1826's conversion). ~180 lines of teardown and signal code.
Question:  none (stop over continue; a capture that must outlive its terminal runs under tmux or nohup: a guide line)
```

## Required Fix

A SIGHUP during the capture is handled like SIGTERM: the books land and stderr names it.

## Out of Scope

SIGKILL.

## Acceptance Test

tracer2.py with SIGHUP second, 1000 runs: 0 missing status files. Mutation: no SIGHUP handler (red).
