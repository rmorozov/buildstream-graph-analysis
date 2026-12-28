# UX-1837: an abandoned teardown guard re-sends a stale signal from a collection on any thread

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1649` | **Found by:** round 202's diagnosis of CI's `admission-after-raise` red on PR 397 (`857488627` fixed the test's leak) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3763; the guard is that row's

## Motivation

A `_teardown_signals` generator left paused at its `yield` and freed later by the garbage collector runs `_given_back`
with the handlers it saved and re-sends the signal it held pending. When that collection runs on a pool worker
thread, the signal lands on the main thread inside whatever stop step it is in: CI's 3.12 job wrote an extra
`pool-stop` error row this way (582 "Exception ignored in `_teardown_signals`" warnings, job 145994222981). The
leak was the checkpoint walk's (fixed in `857488627`); production reaches it only by abandoning a paused guard.
Forcing repro: `/mnt/project-files/round-202-filings/ux1837/force.py` (3.12: 3 of 3 before the test fix).

## Decomposition

surfaces: `_teardown_signals` and `_given_back` in `tools/jobserver/shutdown.py`
guards: a guard closed by a collection on a second thread restores nothing stale and re-sends nothing
gap: a finalizer runs the restore on whatever thread collects
track: judgement

## Required Fix

A guard closed by its finalizer, or off the thread that opened it, restores no handlers and re-sends no signal; it says so.

## Out of Scope

The checkpoint walk's own leak (`857488627`).

## Acceptance Test

`force.py` with the test fix reverted reads `[admission-stop]` only on 3.12. Mutation: restore from the finalizer again (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3763`](UX-3763-guards-of-the-pool-and-the-process-that-cannot-fail-on-what-they-name.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): abandoned paused guard collected on a worker thread. Under capture_owner (the product path) nothing is swapped and nothing is re-sent.

```text
bare: Exception ignored in _teardown_signals ... ValueError: signal only works in main thread
      outer handler got 2
owned: after collect: no signal re-sent, seen [2]
```
