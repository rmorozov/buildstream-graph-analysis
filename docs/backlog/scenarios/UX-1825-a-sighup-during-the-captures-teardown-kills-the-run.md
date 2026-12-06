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

## Required Fix

A SIGHUP during the capture is handled like SIGTERM: the books land and stderr names it.

## Out of Scope

SIGKILL.

## Acceptance Test

tracer2.py with SIGHUP second, 1000 runs: 0 missing status files. Mutation: no SIGHUP handler (red).
