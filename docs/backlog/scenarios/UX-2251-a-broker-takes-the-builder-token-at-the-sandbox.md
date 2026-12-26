# UX-2251: a broker takes the builder token at the sandbox, in the scheduler's order

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2215, UX-2220 | **Found by:** UX-2215's reading (round 225) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Lows:** `pool` · slow

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Under `UX-2213` a builder slot holds its token from the job's start to its end: staging, `Running commands` and
the artifact commit. `UX-2215` filed the broker that takes it at `_execute_action` instead and returns it at the
exit, and measured first whether the slot time outside the sandbox is worth it; this row is that broker, filed and
not built, so the reading decides.

## Decomposition

surfaces: `tools/jobserver/bst_scheduler.py`, `tools/jobserver/bst_patch.py` (one more hooked source),
`docs/design/jobserver-protocol.md`
guards: grants in heap order; a cancelled or failed sandbox returns its token
gap: none built
track: systems lane, design gate (`UX-1904`): one Decision with `Proof:`, then the breaker's design pass

## Required Fix

Only if `UX-2215`'s outside share is material on the owner's 16-core reading or a real project: builders cap the
elements in flight, a token is taken at `_execute_action` entry and returned at its exit, granted in the
scheduler's heap order.

## Out of Scope

Critical-path priority beyond BuildStream's depth order (`UX-2140`'s neighbourhood).

## Acceptance Test

`tests/unit/test_the_sandbox_broker_grants_in_queue_order.py`, mutation: grant FIFO, and the order case reds.
