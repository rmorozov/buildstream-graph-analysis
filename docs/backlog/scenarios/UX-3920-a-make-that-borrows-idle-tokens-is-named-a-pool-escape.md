# UX-3920: a make that borrows idle tokens is named a pool escape

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-2044`'s reproduction, round 330 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

Under `adaptive`, the default, a relay lends a `make -jN` idle tokens past N. `UX-1859`'s rule reads any make over its relay's width as an escape, so the report says
of a make whose every job was paid for that it started a pool of its own. A pool of 4, eight recipes, the gate loaded, hook and ledger read by `read_jobserver_escapes` (`e9fc7c600`):

```text
command                          4.2.1             4.3        4.4.1
make -j2                         named             named      named
Makefile MAKEFLAGS += -j2        no pool minted    named      named
Makefile MAKEFLAGS += -j8        no pool minted    not named  not named
```

## Decomposition

surfaces: `relay_bindings` in `tools/native_trace/pool_escapes.py`
inputs: `-jN` below and above the pool; `ceiling`, `adaptive`; a ledger cut mid-run
gap: the width is a floor under `adaptive`, not a bound
track: bounded; [`UX-1844`](UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md)'s Decision carries it

## Required Fix

A make on a relay's pool is named only when it ran more jobs at once than its relay held tokens for.

## Out of Scope

Whether `adaptive` is the right default.

## Acceptance Test

The table's cells name nothing, and a make over the tokens its relay held is still named. Mutation: the bound read as the width (red).
