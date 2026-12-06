# UX-1826: an interrupt in pool stop is reported as "Interrupted before the build started ... Nothing was captured"

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 202's UX-1590 verifier (tracer2.py, 941 of 1000 runs) | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

The CLI catches a bare KeyboardInterrupt (tools/bst_native_build_tracer.py, the capture command's handler) and
prints "Interrupted before the build started ... Nothing was captured" even when the interrupt was cut in `pool.stop`
after the build and the books were copied out: 941 of 1000 tracer2.py runs at round 202's head, the same on
973fd4d6. A disk-full error during the small copies becomes the interrupt's `__context__` and never reaches stderr.

## Decomposition

surfaces: the capture command's KeyboardInterrupt handler in `tools/bst_native_build_tracer.py`
guards: tracer2.py's stderr after a stop interrupt, and after ENOSPC in a small copy
gap: the handler does not know how far the run got
track: bounded

## Decision

```text
Route:     One flag, `torn`, local to run_traced_build, set on the first line of the teardown `finally` (3268);
           `interrupted` is also set where `halted` catches a KeyboardInterrupt. After `torn`, the outer `except`
           turns any KeyboardInterrupt into CaptureInterrupted(fault=the first OSError on __cause__/__context__).
           main's CaptureInterrupted branch prints that fault and the output directory, so the bare handler only
           ever runs before the build.
Rejected:  main checks the output dir for books (an earlier run's files or another writer); bga.progress's phase
           (a module global the snapshot also writes); "may have captured" (still false); main reads __context__
           (knows the fault, not how far the run got)
Files:     tools/bst_native_build_tracer.py (344-356, 3263-3306, 11872-11903);
           tests/unit/test_an_interrupted_pool_stop_still_copies_the_books_out.py (expects CaptureInterrupted; the
           walk gains ENOSPC); tests/unit/test_the_pool_owns_its_fds_from_open_to_close.py (INTERRUPTED kinds past
           the teardown's first line expect CaptureInterrupted; start_interrupt stays bare);
           tests/unit/test_an_interrupt_after_the_build_never_says_nothing_was_captured.py
Size:      95
Guard:     the walk in test_an_interrupted_pool_stop_...: once the teardown began the caller holds
           CaptureInterrupted, never a bare KeyboardInterrupt, and an injected ENOSPC is its `fault`. The new file
           runs main on a capture cut in stop: stderr never says "Nothing was captured" and names errno 28 and the path.
Mutation:  the outer check back to `if not interrupted: raise` (walk red); the `halted` catch leaves `interrupted`
           unset (lone SIGINT + ENOSPC red); fault not printed (CLI red); the old message after teardown (CLI red)
Class:     product (R1)
Invariant: from the teardown's first line on, first and second signal each drawn from SIGINT/SIGTERM/SIGHUP at any
           line event, ENOSPC injected at a status dump, the ledger, decisions, invocations, argv, the diagnostics
           copies or the raw publish: every file written before the faulted one is whole, the raw log is whole or its
           kept path named, nothing half-written, the caller holds CaptureInterrupted, exit 128+signal. Walk: `_twice`
           to 30 seeds, each printing its draw; sentinel TERM/HUP handlers so a mutation fails an assert, not the worker.
Proof:     "did the run reach its teardown" -> `torn`, a frame local written once by the main thread; handlers only
           raise; pool threads and other processes cannot reach it. "what stopped it" -> the exception chain
           run_traced_build raises, built on the main thread alone.
Split:     one track with UX-1825, this commit first
Question:  none
```

## Required Fix

An interrupt after the build says what was captured and where; an OSError behind it is printed.

## Out of Scope

A third interrupt.

## Acceptance Test

tracer2.py 100 runs: no "Nothing was captured" where an output directory holds books; an injected ENOSPC is named on stderr. Mutation: the old message (red).
