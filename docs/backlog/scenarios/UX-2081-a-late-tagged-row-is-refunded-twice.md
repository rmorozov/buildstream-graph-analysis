# UX-2081: a late tagged row is refunded twice

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1832` | **Found by:** lane C architect, residual 2; breaker brk213 pass 2 (`straddle_tagged.py nodec late tagged`; the old-client suspect, fixed for untagged rows in UX-1832) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3760; the guard is that row's

## Motivation

A tagged holder of e#1's proxy whose acquire row lands after e#1's exit closed its holds is refunded by the audit into e#2's proxy (or, e not running and no fifo, to the vault), though e#1's exit already paid it. `python3 -I /mnt/project-files/laneC-round-214/rep/straddle_tagged.py <tree> <dir> nodec late tagged`: surplus 1 on main and on the lane C prototype; dec mode vault 4, surplus 0. UX-1832 closes the untagged face (an untagged row of an exited element is closed unrefunded); tagged rows keep UX-854's refund into the running proxy.

## Decomposition

surfaces: the audit's tagged branch in `Broker._audit_wrapper_leaks`
guards: straddle_tagged late, nodec and dec; a tagged row with no fifo landing late
gap: a tagged hold says whose build, not which tenure of it
track: judgement

## Required Fix

A tagged hold drawn from e's proxy that e's exit may have paid is never refunded again: refund into the proxy only for a hold e's current tenure took, else close it unrefunded.

## Out of Scope

Untagged rows (UX-1832); a mint whose row lands after the drain (UX-1823).

## Acceptance Test

`straddle_tagged.py nodec late tagged` reads surplus 0, vault 4. Mutation: refund every running tagged hold into its proxy again (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3760`](UX-3760-the-pool-s-books-give-a-wrong-verdict-when-a-row-a-witness-or-a-holder-is-missing.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): straddle_tagged.py nodec late tagged. With a decisions file (what the tracer passes) surplus is 0, as at filing.

```text
nodec late tagged: 'vault': 4, 'surplus': 1
dec late tagged:   'vault': 4, 'surplus': 0
```
