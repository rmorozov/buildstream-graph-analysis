# UX-3823: a make idle for a second before it escapes loses its history

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 328's breaker, `tools/native_trace/pool_escapes.py` | **Serves:** a reader of a report's escape rows | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`make -C a` runs 6 tools at once, is idle for 3.4 s, then has one child on a foreign pool, under a ceiling of 4. The streaming reader gives the make
`width_used` 1, 1 descendant and 100 us of CPU, and adds a "sandbox over the ceiling" row of 6. The whole log gives 6, 7 descendants, 700 us and no
sandbox row. The released make's sums went to its parent, and the replay finds its old key with no reason.

## Decomposition

surfaces: `tools/native_trace/pool_escapes.py` `_release`, `_resurrect`, `_link`
inputs: an escape after a silence, by a foreign child, by an exec, with and without a ceiling
track: judgement: the streaming read against the whole one

## Required Fix

A released process that comes back takes its sums and its replay key with it.

## Out of Scope

A make that escapes with no such silence, which reads right.

## Acceptance Test

The case above reads the same with `slack=1.0` and `slack=None`.
