# UX-2062: a recipe that strips MAKEFLAGS below a pool runs its make at its own width

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2011 | **Found by:** the lane E breaker's design pass 1, round 219 (2026-12-13, P1; breakE/NOTES.txt) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — not started; the guard is the strip cells in
tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py

## Motivation

The test is a recipe below a trusted pool that empties or unsets MAKEFLAGS before its sub-make: brk402b's h.py,
`k=3 plus=+ mk=4.4.1 jobs=8 pool=4`.

```text
npre="MAKEFLAGS= "          main peak 24    fix2 (lane E pass 1) peak 24
npre="env -u MAKEFLAGS "    main rc 2       fix2 peak 24    (UX-1927 turns the set -u crash into a mint)
laneE/fix3 (this Decision)  peak 3, rc 0, 24/24, vault 3/3, both cells, gated and gateless
```

A wrapped make with no auth execs untouched ("No auth: untouched"), so its argv `-j8` mints a pool of its own
below the pool its ancestor joined. Invariant J1.

## Decomposition

surfaces: `bga_run_make` (`tools/jobserver/client/wrappers/_common.sh`)
guards: a strip cell (empty, unset) below a relayed pool and below a gated hand-off; 4.2.1, 4.3, 4.4.1; `+` and plain
gap: no state tells a make that an ancestor named a pool
track: judgement, which state marks "below a pool"

## Required Fix

A wrapped make with no auth, below a make whose wrapper saw an auth, never runs wider than one slot: peak <= 4 in
the cells above.

## Decision

```text
Route:     bga_run_make exports BGA_POOL_ABOVE=1 whenever MAKEFLAGS names an auth, before the trust test, so the
           whole subtree carries it. That moves UX-2011's export, which there sits on the refused path, onto every
           auth. A wrapped make with no auth, the variable set and a width (UX-2011's bga_env_width and argv scan)
           takes UX-2011's path: -2,-2, argv -j dropped, -j1. SUBPOOL=off still execs untouched.
Rejected:  - BGA_TOKEN_RELAY as the marker: only a relay with a sub-pool sets it; the gated hand-off and the
             unavailable relay do not.
           - Rejoining the relay's sub-pool at fd 700: it needs /proc and a relay above. That is a throughput
             refinement, a separate row if wanted.
           - A marker set by jsgate: it misses gateless captures, and the wrapper already sees every auth.
Files:     tools/jobserver/client/wrappers/_common.sh (bga_run_make: the export, 1 line moved);
             tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py (the strip cells);
             docs/guides/jobserver.md (a make below a pool with no auth runs at -j1)
Size:      35
Guard:     the strip cells: `MAKEFLAGS= ` and `env -u MAKEFLAGS ` before `+make -f in.mk -j8`, 4.2.1/4.3/4.4.1, gated
           and gateless: peak <= 4, rc 0, every job run, vault 3/3 (main 24 / rc 2). A notparallel element
           (MAKEFLAGS=-j1, no auth anywhere) running `make -j8`: untouched, peak 8, as with bst alone.
Mutation:  export only on the refused path (UX-2011 alone): the strip cells read 24.
Class:     product (R4, J1)
Invariant: J1 below a pool, whatever a recipe does to MAKEFLAGS short of scrubbing the environment. The walk is
           UX-2011's draw (MAKEFLAGS kept, emptied or unset).
Proof:     "is this make below a pool?" -> BGA_POOL_ABOVE in its own environment, written only by the wrapper of an
           ancestor make that saw an auth. `env -i` drops it (residual). A stray copy costs throughput, never a slot.
Split:     track W, after UX-2011, in the same PR as UX-1927 (whose `:=` turns the unset crash into this mint)
Question:  none; UX-2011's question (-j1 or the make's own N) decides this row's cells too
```

## Out of Scope

- A recipe that scrubs the environment (`env -i make -j8`): no marker survives; the classifier names the make.
- Ninja, cmake and the other wrapped tools below a stripped MAKEFLAGS (`bga_run_wrapped`).
- Rejoining the pool instead of -j1.

## Acceptance Test

The strip cells read peak <= 4, rc 0, all jobs, vault 3/3, gated and gateless, on 4.2.1, 4.3 and 4.4.1; the
notparallel cell reads 8. Mutation: the export moved back to the refused path, and the strip cells read 24.

## Outcome
