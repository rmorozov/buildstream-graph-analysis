# UX-2082: the harness's zombie oracle is keyed by pid

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** lane C architect tracing seed 1009 (`/mnt/project-files/round-202-filings/seed1009/`), residual 4 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`Harness._is_gone` reports "judged alive; pid P is a zombie" when any process with pid P is a zombie at the end of the call. In seed 1009 the zombie that answered the kill (h.bst's invocation 3013) was reaped during the stat open's park, and a host client that reused 3013 became the zombie the message names. A reused pid can raise a violation for a process the auditor never judged, or name the wrong one.

## Decomposition

surfaces: `Harness._kill`, `Harness._is_gone` in `tests/jobserver_harness.py`
guards: a reuse of the zombie's pid inside one judgement
gap: the oracle records a pid, not the process that answered
track: bounded

## Required Fix

`zombie_kills` records the answering process (client or sandbox identity), and the check compares identities.

## Out of Scope

The product's liveness reads (UX-1821).

## Acceptance Test

A scripted reuse inside one `_is_gone` call raises no violation for the reusing process; seed 1009's drawonly schedule still reds on 973fd4d6's audit.py. Mutation: compare pids again (red).
