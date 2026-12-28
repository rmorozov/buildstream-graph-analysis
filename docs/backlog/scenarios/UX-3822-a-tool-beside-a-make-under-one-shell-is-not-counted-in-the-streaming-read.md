# UX-3822: a tool beside a make under one shell is not counted in the streaming read

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 328's breaker, `tools/native_trace/pool_escapes.py` | **Serves:** a reader of a report's `width_used` | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`sh -c 'make -C a & cc x'`, every process ENDing in order: 2 at once, and the streaming reader says 1; the whole log says 2. A pending tool keeps an open slot only
as a driver's own child, so one under a shell that a make covers has none. It is the shape of all five too-low trees the breaker cut down. After
`UX-3390`, 1,500 random trees in which every process ENDs read too low in 163 and too high in none (main: 327 and 130), and with execs of jobs in 241 and 207.

## Decomposition

surfaces: `tools/native_trace/pool_escapes.py` `_pend`, `_is_job`
inputs: a tool, a job shell and a make in each order under one shell; each quiet past the slack; an exec of a job
track: judgement: the streaming read against the whole one

## Required Fix

A pending tool under a covered shell keeps an open slot of its own, and the shell's slot follows its children's.

## Out of Scope

The whole-log reading, which is right.

## Acceptance Test

The case above reads 2 with `slack=1.0`; the random trees read too low in fewer than 20 of 1,500.
