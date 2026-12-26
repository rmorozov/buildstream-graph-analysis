# UX-3922: what still takes a make past the pool with the gate on

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 330's breaker on 71186d455 (`UX-1844`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `make-client` · over-pool

**Guard:** none — open, no guard named yet

## Motivation

`UX-1844` cuts the pool's word from a make's flags where its argv sets a width. The word can still reach make's second read through a variable of another name, which stays whole
because a recipe may hand it on. A pool of 4, ten jobs, gated, 3 with no capture; the same before `UX-1844`, and named in the report:

```text
make -j3 F="$MAKEFLAGS" 'MAKEFLAGS=$(F)'                                   4.3, 4.4.1   10
S="$MAKEFLAGS" make -j3 'MAKEFLAGS=$(S)'                                   4.3, 4.4.1   10
export SAVED := $(MAKEFLAGS); recipe $(MAKE) -j3 'MAKEFLAGS=$$(SAVED)'     4.4.1        10
```

No project was seen to write one. The group's other findings are in `python3 tools/dev_lows.py --group make-client over-pool`.

## Decomposition

surfaces: `hide()` in `jsgate.c`
inputs: the three above; a user's variable that a recipe hands on, which keeps its word
gap: the gate reads names, not what make expands them to
track: judgement - cut wherever argv surely sets a width and drop `assigns()`, at the cost of make's `-jN forced in submake` line, or left as named; no more of make's assignment grammar (round 330's advisor)

## Required Fix

A make at `-jN` whose `MAKEFLAGS` value expands to the pool's word runs inside the pool, or the row ends with a reason.

## Out of Scope

A bare `-j` (the owner's word of 2026-12-11); a make no gate loads in.

## Acceptance Test

The three inputs peak at 4 or less, and `make -j3 MINE="$MAKEFLAGS"` keeps its word. Mutation: the fix undone (red).
