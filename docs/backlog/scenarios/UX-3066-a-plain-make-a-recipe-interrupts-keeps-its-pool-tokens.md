# UX-3066: a plain `make` that a recipe interrupts keeps the pool tokens it held

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's attack on PRs 483 and 485, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A make with no `-jN` joins the pool as a client of its own, and GNU make 4.4.1 does not give its tokens back when a signal ends it.
A recipe that carries on (`timeout 60 make || make`) then has fewer for the next one, until the sandbox ends. On a pool of 3, with
four 2 s jobs up when TERM lands:

```text
make                          0 of 3 left
make -j4                      3 of 3        through the relay
jobserver_pool.py -j4 make    3 of 3        UX-3061 gives the make its width, so it relays
jobserver_pool.py make        0 of 3        no width in the call, none in JOBS
```

## Decomposition

surfaces: `bga_run_make` in `tools/jobserver/client/wrappers/_common.sh`, `tools/jobserver/client/token.c`
inputs: TERM, INT and KILL of a make with no `-jN`, a bare `-j`, `cmake --build` on Makefiles
journey: a recipe that bounds its build with `timeout` and retries
gap: tokens held by a dead client
track: judgement

## Required Fix

The tokens of a make that a signal ends go back to the pool while its sandbox lives, by a relay with no ceiling or by a holder that
outlives it.

## Out of Scope

A sandbox that ends: the audit pays its tokens back.

## Acceptance Test

Each of the four lines above reads 3 of 3.
