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

## Required Fix

An interrupt after the build says what was captured and where; an OSError behind it is printed.

## Out of Scope

A third interrupt.

## Acceptance Test

tracer2.py 100 runs: no "Nothing was captured" where an output directory holds books; an injected ENOSPC is named on stderr. Mutation: the old message (red).
