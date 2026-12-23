# UX-2731: the seeded walk never asks whether a dead holder's token came home

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 254's breaker, pass 2 | **Serves:** a session changing the broker | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

The walk's invariants bound the pool from above: it reds when a token is paid twice. A token lost until the stop breaks none
of them. In round 254 the head `65091202f` left dead holders' tokens unpaid while the build ran, the walk was green over it,
and only the breaker's own fuzzer (`/mnt/project-files/laneJ-round-254/breaker-4/fuzz4.py`), which checks at quiet, saw it.

## Decomposition

surfaces: `tests/jobserver_harness.py`
inputs: a dead holder whose row was read; one with no row; a decisions file that started over; a proxy never quiet
gap: no check at quiescence
track: judgement

## Required Fix

After some ticks with nothing failing and nobody moving, free plus held plus the documented residuals is the pool.

## Out of Scope

The residuals themselves: a rowless token beside a released living process (`UX-2083`).

## Acceptance Test

Seeds 0 to 2000 are green. Mutation: `_pay_dead` returns False (red on a named seed).
