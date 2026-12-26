# UX-2142: the pool's own share goes to the least-slack element first

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2141 | **Found by:** UX-2016's Decision (round 217, 2026-12-11) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Lows:** `pool` · slow

**Guard:** none — open; a design row first

## Motivation

Conditional on `UX-2141` reading a loss beyond its spread. With two token clients, the Broker (UX-849) already grants
least-slack-first, but only under `--plan`; with no plan, an order from the cached `bst artifact log`
durations or the graph's depth could feed it (`cached_logs.py` and `structural_ranking` until `UX-2611`; at 7fcf16725). UX-2016 measured the ranked Broker at
giant eff 2.77 on examples/13, where the vault was empty: ranking helps only once `UX-2140` keeps the pool fed.

## Decomposition

surfaces: `tools/jobserver/broker.py`, `tools/jobserver/lifecycle.py`, the tracer's wiring
guards: `mixed` and UX-2141's fixture; the seeded walk with a ranked grant
gap: with no plan, grants are unranked between token clients
track: judgement — an architect's Decision with `Proof:` and a breaker pass first (systems lane)

## Required Fix

A Decision: the rank's source with no plan, an ageing bound (a live element whose proxy was empty 1.0 s, 4 ticks of
UX-1517's `proxy_empty_s`, while a lower rank got a grant takes the next grant), and the books' invariants.

## Out of Scope

The withdraw rule (`UX-2140`).

## Acceptance Test

`auto32 <= off32` on `mixed` and on UX-2141's fixture, 3 repeats; the seeded walk keeps the books whole with a ranked grant.

## Outcome
