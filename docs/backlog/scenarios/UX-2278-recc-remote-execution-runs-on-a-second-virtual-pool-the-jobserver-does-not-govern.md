# UX-2278: recc remote execution runs on a second virtual pool the jobserver does not govern

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2275 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route, deferred) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Deferred from UX-2270's Decision v4.3: recc remote execution on a second virtual pool: a pool the jobserver does not govern is a corner case the lab exists for. Blocked on a local execution service; a researcher reads buildbox-worker and buildbox-run-bubblewrap against casd first.

## Decomposition

surfaces: tools/vcpu/ (after UX-2275)
guards: none yet
gap: the lab cannot run this case
track: an architect shapes it once UX-2275 lands

## Required Fix

An architect's Decision for this row, attacked by the breaker before it is built (UX-1904).

## Out of Scope

Speed claims and calibration to a real host (UX-2270).

## Acceptance Test

The Decision names Files, a Guard, a Mutation and a `Proof:`; `dev_breaker_due.py --design` passes on this file.

## Notes

Round 282, 2026-12-23: the local execution service it waited for is a second `buildbox-casd --bind=127.0.0.1:PORT
--buildbox-run=RUNNER --jobs=N`, with BuildStream's `remote-execution` block pointing at it; RUNNER may sleep first, to stand
for the network. Read with it: `UX-3182`. Commands: [3](../../audits/data/round-282-recc/commands.txt).

Round 287, 2026-12-24: the second pool is no longer ungoverned by design: `UX-3182`'s Decision makes it a FIFO of farm tokens that a
compile takes before it lends its own. What is left here is the lab's cell for it, once that is built: a farm as in round 287's
[commands](../../audits/data/round-287-recc/commands.txt) 3, both pools' books read together.
