# UX-3924: a `$(shell ...)` in a recipe reads as one job past the relay

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 330's breaker on 33700e5f5 (`UX-3921`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

Make expands a recipe before it waits for the job's token, so its `$(shell ...)` runs beside the job before it. The reader counts it as a job slot, one over what the relay held, and names a
make that paid for every job. The recipe is `sleep 0.3; : $(shell echo $@)`, a pool of 3, the gate on, 4.3 and 4.4.1:

```text
make -j2, make -j3                                    named; without the $(shell), not      main names both either way
BGA_POOL=1:1:/nope env -u MAKEFLAGS make -j8, peak 1  named, 8 slots                        main runs 6 there
```

## Decomposition

surfaces: `own` and `_reason` in `pool_escapes.py`
inputs: a `$(shell)` in a recipe, on 4.3 and 4.4.1; a real job past the bound by one
gap: a kid of make is read as a job whatever started it
track: judgement - what a START tells of a `$(shell)` child: its word, its `MAKELEVEL`. A bound one wider is refused: it hides a real escape of one job, which four cells hold

## Required Fix

A `$(shell ...)` child is no job slot of its make.

## Out of Scope

`$(shell ...)` at parse time, which no job runs beside.

## Acceptance Test

The inputs above name nothing; a make one job past its relay is still named. Mutation: the child counted (red).
