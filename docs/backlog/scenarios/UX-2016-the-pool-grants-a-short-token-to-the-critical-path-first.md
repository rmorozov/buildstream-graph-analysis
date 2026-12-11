# UX-2016: the pool grants a short token to the critical path first

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan on the backlog overview thread, 2026-12-11 (decision D2 on `UX-2009`: an architect designs the critical-path route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; a design row, its Acceptance Test names the Decision and the attacks

## Motivation

`UX-2009`: with 32 builders on 8 CPUs, `auto` is +10.7% against `off`, because the pool hands a free token
to whichever holder asks first. The giant on the critical path waits behind 24 single-core jobs. The Graviton reading
of the same graph at 8 builders was -18%, so the loss comes from the order, not the pool.

## Decomposition

surfaces: the pool's grant path (`tools/jobserver/`: broker, controller, proxies); where a critical-path rank comes
from at capture time (the graph is known before the build; durations only from a prior run)
guards: the `mixed` leg's `auto32` against `off32`; a unit walk with a critical-path holder waiting behind narrow
ones; the seeded harness's books under a priority grant
gap: grants are FIFO across elements
track: judgement — architect first. A systems lane (round 207 rule): one Decision with `Proof:`, then the breaker
attacks the design into `## Attacks` (`dev_breaker_due.py --design`) before any code

## Required Fix

An architect's Decision for critical-path-first grants: the rank's source (graph depth, prior durations, or both),
how a per-element proxy is preferred without starving the rest (an ageing bound), what happens when no rank is known,
and the invariants the books keep. Then the implementation rows it names, filed from the Decision.

## Out of Scope

The warning, `UX-2015`. Changing BuildStream's own scheduler.

## Acceptance Test

The Decision carries `Proof:` and the breaker's `## Attacks` with no open High. Its implementation rows are filed,
each with an Acceptance Test that reads `auto32 <= off32` on the `mixed` leg (8 CPUs, 3 repeats) and the books
whole on the seeded walk.

## Outcome
