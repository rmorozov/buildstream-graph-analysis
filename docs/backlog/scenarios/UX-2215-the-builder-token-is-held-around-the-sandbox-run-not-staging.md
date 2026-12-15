# UX-2215: the builder token is held around the sandbox run, not through staging and commit

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2213 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A 2.8.2 `PROCESS` slot is held for the whole build job: staging, the sandbox run and the artifact commit. The
first two and the last are I/O, so a token held there is a core nobody computes on. Taking it at the sandbox loses
BuildStream's order unless the waiters are ranked in-process; this row measures whether that is worth doing.

## Decomposition

surfaces: the launcher module (a broker that hands vault tokens to waiting sandbox threads in the scheduler's
heap order), `docs/design/jobserver-protocol.md`
guards: the broker grants in queue order; held-token seconds outside sandboxes
gap: the share of held-token time outside any sandbox is unmeasured
track: from UX-2210's Decision; measure first, build only if the share is material

## Required Fix

First the reading: on examples/13 and 11-serial-giant under `UX-2213`, the seconds a builder token is held
outside `_execute_action`. If it is past the Decision's threshold, the broker: builders cap elements in flight,
and a token is taken at `_execute_action` entry and returned at its exit, granted in heap order.

## Out of Scope

Critical-path priority beyond BuildStream's own depth order (`UX-2140`'s neighbourhood).

## Acceptance Test

The held-outside-sandbox share is pasted per example with its run id (CodSpeed x64); if the broker is built,
`tests/unit/test_the_sandbox_broker_grants_in_queue_order.py` with mutation: grant FIFO, and the order case reds.
