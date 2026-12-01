# UX-1517: demand and grant latency are not observed, so starvation cannot be told from an idle pool

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

## Outcome
