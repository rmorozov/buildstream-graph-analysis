# UX-1514: the report has no token hold times per tool and element

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R1, R4 | **Topic:** analysis | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

Row 17 of the jobserver scenario doc (2026-12-01), shaped for round three and taken by no
round. The ledger has every acquire and release with `element`, `inv` and `pidns`, but the
report publishes no hold time, so a tool that sits on tokens is invisible.

## Decomposition

surfaces: `tools/jobserver/ledger.py`; the report's `jobserver` block
guards: a fixture ledger with known holds
gap: none
track: mechanical

## Required Fix

Per tool and per element: hold p50, p95 and max, and the peak number of concurrent holders,
from acquire/release pairs joined on `(pid, inv, pidns)`.

## Out of Scope

A viewer chapter.

## Acceptance Test

A fixture ledger with three known holds reads back their p50, p95, max and peak. Mutation:
join on bare pid (red on the two-namespace case).

## Decision

## Outcome
