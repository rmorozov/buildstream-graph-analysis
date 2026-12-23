# UX-2760: several relays offer their tokens to one another before a ready build gets one

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2672 | **Found by:** UX-2672's breaker design pass (round 258), 2026-12-23 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A relay offers a token by resting it in the vault, and whoever reads it first has it. A relay short of its width waits
there in the same `poll` as bst, so beside several wide makes most offers go from one to another. 16 slots, `make -j16`
over jobs of 0.3 s, three builds under the patched scheduler's floor waiting (`e3.py`, 20 s each):

```text
1 relay    the third build at 0.11-0.45 s
2 relays   2.6 s
4 relays   not in 20 s, the second at 11.3 s
main 443a2e8d1, any number: none, or one in 9 s
```

## Decomposition

surfaces: `tools/jobserver/client/token.c` (the relay's take), `tools/jobserver/bst_scheduler.py` (who waits),
`docs/design/jobserver-protocol.md`
input classes: 1, 2 and 4 relays; builds under the floor, past it, none waiting; no patched bst at all
gap: nothing tells a relay that a build under the floor waits
track: judgement, systems, with a design first

## Required Fix

A build under the floor wins an offer within about the time it does beside one relay, however many relays share the pool.
One idea to weigh: bst publishes one byte beside the gate file while such a build waits, and a short relay then leaves a
resting token to it.

**Invariant:** the relay's books (`UX-1910`), unchanged; a stale byte costs no make its tokens for good.

## Out of Scope

Shares between makes when no build waits.

## Acceptance Test

Beside four relays the three builds start within 4 s; with no build waiting two relays still settle near half each; a
byte left behind by a dead bst starves no relay.
