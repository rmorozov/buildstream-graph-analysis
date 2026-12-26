# UX-3775: a recc started by a script, by the loader or in another pid namespace is read wrong

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R2, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `caches` · wrong-figure, `caches` · wrong-element

**Guard:** none — open, no guard named yet

## Motivation

The cache report knows recc by its process name and by the first program of its process. A shell script named recc, a static shell that execs it and `ld.so recc` each give one recc too many, one too few, or its time to another class.

The lines that wait with it: `dev_lows.py --group caches wrong-figure`, `dev_lows.py --group caches wrong-element`.

## Decomposition

surfaces: `tools/native_trace/recc_cost.py`, `tools/cache_watch.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

One recc is one invocation however it was started, and a casd belongs to the build that started it.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each case of the group reads one invocation and the same CPU as a plain recc. Mutation: the name of the first program used alone.
