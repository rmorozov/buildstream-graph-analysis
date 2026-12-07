# UX-1828: the jobserver harness never runs a host-pid client on a proxy FIFO

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1721` | **Found by:** round 202's breaker (`defer_double.py`, /mnt/project-files/round-202-breaker/brk/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`spawn(element=None)` always reads the vault, so no seed puts an untagged host-pid holder on a sandbox's proxy.
The breaker's double refund (an untagged holder dying while its element's exit is deferred: vault 5, pool 4) lived
in exactly that gap while 4,050 seeds stayed green.

## Decomposition

surfaces: `Harness.spawn` and the client model in `tests/jobserver_harness.py`
guards: the walk with host-pid clients on proxies
gap: an actor the product meets the walk never draws
track: bounded

## Required Fix

The walk draws host-pid clients on proxy FIFOs.

## Out of Scope

A client in a third pid namespace.

## Acceptance Test

defer_double.py's schedule reached by a seed; `python3 -m tests.jobserver_harness 0 2000` 0 red at the head. Mutation: the round-202 fix to the audit skip reverted (a seed reds).
