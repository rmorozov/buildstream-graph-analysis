# UX-1517: demand and grant latency are not observed, so starvation cannot be told from an idle pool

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`vault_empty_s` is an endpoint estimate from the vault's readable count at each tick
(`UX-1463`); Ruslan's review measured 0.98 s empty where it read 0. No client records how long
it waited, and broker grant latency is assumed to be at most one 250 ms tick, never measured.
A FIFO promises no order, so starvation is a stat, not a guarantee.

## Decomposition

surfaces: the client's ledger row (`UX-1512`); `tools/jobserver/ledger.py`
guards: a scripted wait with a known length
gap: the clock - one monotonic source across sandboxes
track: bounded

## Required Fix

Clients record wait start and grant time; the report publishes wait p50/p95/max per element
and broker grant latency, and stops calling any of them a bound.

## Out of Scope

Ordering grants.

## Acceptance Test

A client held off for a known time reads back that wait. Mutation: record the grant time
as the wait start (red).

## Decision

Architect, 2026-12-02. Premise correction: the wrappers never wait - their acquire is a non-blocking probe with a 50 ms budget (`_common.sh:256-270`); the broker ticks at 100 ms (`pool.py:71`), the controller at 250 ms; make and ninja wait on the FIFO themselves, unrecorded.

```text
Route:     the UX-1512 helper's acquire row carries `want`, `got`, `wait_s` (CLOCK_MONOTONIC, first poll to last byte
           or deadline); Broker.tick logs per element `proxy_empty_s` (endpoint estimate); ledger.py publishes wait
           p50/p95/max and the short-acquire share (got < want) per element, and drops any wording calling a tick a bound
Rejected:  wall `t` differences; hook.c timing read() on the jobserver fd in every process (see the open question);
           per-sandbox clocks
Files:     tools/native_trace/token.c; tools/jobserver/pool.py (Broker.tick); tools/jobserver/ledger.py;
           docs/design/jobserver-protocol.md; tests/unit/test_a_held_off_client_reads_back_its_wait.py (new)
Guard:     tests/unit/test_a_held_off_client_reads_back_its_wait.py - 300 ms deadline, vault refilled at 200 ms: wait
           200 ms +- one poll, got == want; no refill: wait == deadline, got 0
Mutation:  record the grant time as the wait start; wait from wall `t` under a scripted clock step
Class:     product (R4)
Invariant: none new; UX-1512's single O_APPEND write holds
```

Open question for Ruslan: measure the wrapped tools' shortfall (the helper) or native make/ninja waits (hook.c in every process)? Estimate ~220 lines, opus. After UX-1512 and the UX-1514/1515 track.

## Outcome
