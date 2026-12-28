# UX-2082: the harness's zombie oracle is keyed by pid

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** lane C architect tracing seed 1009 (`/mnt/project-files/round-202-filings/seed1009/`), residual 4 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3763; the guard is that row's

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

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3763`](UX-3763-guards-of-the-pool-and-the-process-that-cannot-fail-on-what-they-name.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): called Harness._is_gone with the pid reaped and reused by another zombie between kill and check (UX-2671 covers only a second kill).

```text
["holder (7, '', '') judged alive; pid 7 is a zombie"]
```
