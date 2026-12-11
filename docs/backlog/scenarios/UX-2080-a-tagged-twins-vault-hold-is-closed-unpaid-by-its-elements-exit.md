# UX-2080: a tagged twin's vault hold is closed unpaid by its element's exit

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1834` | **Found by:** lane C architect, residual 1; breaker brk213 (`misc.py twin`, `straddle_tagged.py nodec x tagged`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`_closed_tail` closes every hold tagged e at e's exit, whatever FIFO it read. A twin of e bound to the vault (`fifo` the vault, `element` e) is closed with no refund though e's exit never paid it; when it dies its token is never returned. `python3 -I /mnt/project-files/laneC-round-214/rep/misc.py <tree> <dir> twin`: vault 3 of 4 on main and on the lane C prototype. Safe side: the pool runs one short until stop.

## Decomposition

surfaces: `_closed_tail` in `tools/jobserver/broker.py`
guards: a tagged vault twin dying after its element's exit
gap: the exit closes tagged holds by tag, not by the pool they drew from
track: judgement

## Required Fix

An exit closes only the tagged holds whose source (`Broker._source`) is its proxy or a row with no fifo, in leading runs; a vault hold is left to the audit.

## Out of Scope

Untagged holds (UX-1834).

## Acceptance Test

`misc.py twin` reads vault 4 of 4 and the three readers keep one set open. Mutation: close by tag again (red).
