# UX-2730: a close left pending by an outage takes the next sandbox's live hold

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 254's breaker, pass 4 #4 (`q2.py`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

An exit whose ledger read fails leaves its element in `_unclosed`, and the first good read closes every hold tagged with it.
When the outage lasts until the element's next sandbox has taken a token, that live hold is closed as paid. `python3 q2.py
<tree>` in `/mnt/project-files/laneJ-round-254/breaker-4/`, six failed reads, on main and on round 254's head alike:

| the holder | reading |
|---|---|
| lives through the second exit | vault 4 and 1 still held, 5 of 4; then a false surplus of 1 |
| dies in the second sandbox | 3 of 4 for 50 polls, until the second exit |

Outages of two to four failed reads are clean.

## Decomposition

surfaces: `_unclosed`, `_closed_tail`, `_claim` in `tools/jobserver/broker.py`
inputs: an outage from the exit to the next sandbox's first take; a holder that lives, one that dies; tagged, untagged
gap: the pending close names an element, not the sandbox it ended
track: judgement

## Required Fix

A pending close takes only holds the exit it stands for paid.

## Out of Scope

A row that lands after its token was paid (`UX-2083`'s residual).

## Acceptance Test

Both readings above are 4 of 4 with surplus 0. Mutation: the pending close names the element alone again (red).
