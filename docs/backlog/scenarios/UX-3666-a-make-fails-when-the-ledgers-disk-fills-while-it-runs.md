# UX-3666: a relayed make that built everything ends with rc 1 when the ledger's disk fills while it runs

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1849 | **Found by:** round 313's breaker over the farm and `UX-1849` joined, 2026-12-25, pre-existing (`c46c1e50e`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A relay whose `release` row is refused keeps the token for the leak audit and turns make's rc 0 into 1 (`relay_main`). So a build whose every
compile succeeded fails, on account of bga's own ledger. 24 compiles, the ledger on a 16 KiB tmpfs filled at 0.4 s, make 4.4.1:

```text
make -j4, relayed, main                                    rc 1, 13.4 to 14.2 s
$(MAKE) -j4 below make -j1, main (a pool of its own)       rc 0, 2.2 s
the same after UX-1849 (it joins the pool)                 rc 2, 13.4 to 15.1 s
the last with no farm loans                                rc 2, 2.2 to 3.0 s
```

stderr has `the release row was refused; 1 token left to the leak audit`. Every token is accounted for. Under the gate rc stays 0. The rest of the
13 s is finished compiles that wait for their lent token until the farm lets them go.

## Decomposition

surfaces: `token.c` `relay_main`'s exit, `lender.py` (the wait of a finished compile)
inputs: the ledger refusing from the start, half way, on and off; loans out and none; relayed and gated
gap: a refusal of bga's own record is the build's failure
track: judgement — whether any caller needs that rc

## Required Fix

A make that succeeded exits 0 whatever its ledger refuses, and stderr still says so.

## Out of Scope

A width of 1 when the ledger refuses the `acquire` (`UX-1933`).

## Acceptance Test

The table's cells: rc 0, the vault or the audit whole. Mutation: the exit left as it is (red).
